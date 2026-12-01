"""GE Home Sensor Entities - Dispenser"""

import logging
from typing import Any

from gehomesdk import (
    ErdCode,
    ErdFullNotFull,
    ErdHotWaterStatus,
    ErdPodStatus,
    ErdPresent,
    HotWaterStatus,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.util.unit_conversion import TemperatureConverter
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from ..common import GeAbstractWaterHeater
from .const import (
    GE_FRIDGE_SUPPORT,
    HEATER_TYPE_DISPENSER,
    OP_MODE_NORMAL,
    OP_MODE_SABBATH,
)

_LOGGER = logging.getLogger(__name__)

class GeDispenser(GeAbstractWaterHeater):
    """Entity for in-fridge dispensers"""
    
    def __init__(
        self,
        api: ApplianceApiProtocol
    ):
        super().__init__(api)

        # These values are from FridgeHotWaterFragment.smali in the android app (in imperial units)
        # However, the k-cup temperature max appears to be 190.  Since there doesn't seem to be any
        # Difference between normal heating and k-cup heating based on what I see in the app, 
        # we will just set the max temp to 190 instead of the 185
        self._min_temp = 90
        self._max_temp = 190 #185

    @property
    def heater_type(self) -> str:
        return HEATER_TYPE_DISPENSER

    @property
    def icon(self) ->str | None:
        return "mdi:cup-water"   

    @property
    def hot_water_status(self) -> HotWaterStatus:
        """Access the main status value conveniently."""
        return self.appliance.get_erd_value(ErdCode.HOT_WATER_STATUS)

    @property
    def supports_k_cups(self) -> bool:
        """Return True if the device supports k-cup brewing."""
        status = self.hot_water_status
        return status.pod_status != ErdPodStatus.NA and status.brew_module != ErdPresent.NA

    @cached_property
    def operation_list(self) -> list[str]:
        """Supported Operations List"""
        ops_list = [OP_MODE_NORMAL, OP_MODE_SABBATH]
        return ops_list

    async def async_set_temperature(self, **kwargs: Any) -> None:
        target_temp = kwargs.get(ATTR_TEMPERATURE)
        if target_temp is None:
            return
        if not self.min_temp <= target_temp <= self.max_temp:
            raise ValueError("Tried to set temperature out of device range")
    
        await self._async_set_erd_value(ErdCode.HOT_WATER_SET_TEMP, target_temp)

    async def async_set_sabbath_mode(self, sabbath_on: bool = True):
        """Set sabbath mode if it's changed"""
        if self.appliance.get_erd_value(ErdCode.SABBATH_MODE) == sabbath_on:
            return
        await self._async_set_erd_value(ErdCode.SABBATH_MODE, sabbath_on)

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        """Set the operation mode."""
        if operation_mode not in self.operation_list:
            raise ValueError("Invalid operation mode")
        if operation_mode == self.current_operation:
            return
        sabbath_mode = operation_mode == OP_MODE_SABBATH
        await self.async_set_sabbath_mode(sabbath_mode)

    @property
    def supported_features(self):
        return GE_FRIDGE_SUPPORT

    @property
    def current_operation(self) -> str:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Get the current operation mode."""
        if self.appliance.get_erd_value(ErdCode.SABBATH_MODE):
            return OP_MODE_SABBATH
        return OP_MODE_NORMAL

    @property
    def native_current_temperature(self) -> int | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the current temperature."""
        return self.hot_water_status.current_temp

    @property
    def native_target_temperature(self) -> int | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the target temperature."""
        return self.appliance.get_erd_value(ErdCode.HOT_WATER_SET_TEMP)

    @property
    def min_temp(self):
        """Return the minimum temperature."""
        return TemperatureConverter.convert(self._min_temp, UnitOfTemperature.FAHRENHEIT, self.native_temperature_unit)

    @property
    def max_temp(self):
        """Return the maximum temperature."""
        return TemperatureConverter.convert(self._max_temp, UnitOfTemperature.FAHRENHEIT, self.native_temperature_unit)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:  # pyright: ignore[reportIncompatibleVariableOverride]
        data: dict[str, Any] = {}
        
        data["target_temperature"] = self.native_target_temperature
        if self.hot_water_status.status in [ErdHotWaterStatus.FAULT_LOCKED_OUT, ErdHotWaterStatus.FAULT_NEED_CLEARED]:
            data["fault_status"] = self._stringify(self.hot_water_status.status)
        if self.supports_k_cups:
            data["pod_status"] = self._stringify(self.hot_water_status.pod_status)
        if self.hot_water_status.time_until_ready:
            data["time_until_ready"] = self._stringify(self.hot_water_status.time_until_ready)
        if self.hot_water_status.tank_full != ErdFullNotFull.NA:
            data["tank_status"] = self._stringify(self.hot_water_status.tank_full)
        
        return data
