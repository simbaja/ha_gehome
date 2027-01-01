"""Water heater entity for the hot water of refrigerator dispensers."""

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
from homeassistant.components.water_heater import WaterHeaterEntityFeature
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity
from homeassistant.util.unit_conversion import TemperatureConverter
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from ..common import GeAbstractWaterHeater
from .const import (
    GE_FRIDGE_SUPPORT,
    HEATER_TYPE_DISPENSER,
    HOT_WATER_MODE_CUSTOM,
    HOT_WATER_MODE_OFF,
    HOT_WATER_PRESETS,
)

_LOGGER = logging.getLogger(__name__)

# All temperatures are in Fahrenheit, like those of the appliance.
# The limits and the step are those of the SmartHQ app and the refrigerator's screen.
MIN_TEMP = 90
MAX_TEMP = 185
TEMP_STEP = 5
# K-Cup brewers heat the water further
K_CUP_MAX_TEMP = 190
# The appliance has no command to stop heating, only this temperature
OFF_TEMP = 0
# Used until there has been a custom temperature
DEFAULT_CUSTOM_TEMP = 120

ATTR_CUSTOM_TEMPERATURE = "custom_temperature"


class GeDispenser(GeAbstractWaterHeater, RestoreEntity):  # pyright: ignore[reportIncompatibleVariableOverride]
    """The hot water of an in-fridge dispenser.

    The appliance only has a target temperature: setting one starts heating, and
    0 stops it. Water heaters have no presets, so the presets of the SmartHQ app
    are operation modes that each set their temperature."""

    _attr_translation_key = "hot_water"

    def __init__(
        self,
        api: ApplianceApiProtocol
    ):
        super().__init__(api)
        self._custom_temp = DEFAULT_CUSTOM_TEMP

    @property
    def heater_type(self) -> str:
        return HEATER_TYPE_DISPENSER

    @property
    def hot_water_status(self) -> HotWaterStatus:
        """Access the main status value conveniently."""
        return self.appliance.get_erd_value(ErdCode.HOT_WATER_STATUS)

    @property
    def supports_k_cups(self) -> bool:
        """Return True if the device supports k-cup brewing."""
        status = self.hot_water_status
        return status.pod_status != ErdPodStatus.NA and status.brew_module != ErdPresent.NA

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        """Keep the custom temperature, which the appliance does not store."""
        return RestoredExtraData({ATTR_CUSTOM_TEMPERATURE: self._custom_temp})

    async def async_added_to_hass(self) -> None:
        """Restore the last custom temperature."""
        await super().async_added_to_hass()
        stored = await self.async_get_last_extra_data()
        if stored is None:
            return
        custom_temp: object = stored.as_dict().get(ATTR_CUSTOM_TEMPERATURE)
        if isinstance(custom_temp, int) and MIN_TEMP <= custom_temp <= K_CUP_MAX_TEMP:
            self._custom_temp = custom_temp

    @cached_property
    def operation_list(self) -> list[str]:
        """Supported Operations List"""
        return [HOT_WATER_MODE_OFF, *HOT_WATER_PRESETS, HOT_WATER_MODE_CUSTOM]

    @property
    def current_operation(self) -> str:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the preset with the target temperature, if there is one."""
        target = self.native_target_temperature
        if target is None:
            return HOT_WATER_MODE_OFF
        for mode, temperature in HOT_WATER_PRESETS.items():
            if temperature == target:
                return mode
        # This is read for every state update, so it also remembers the custom
        # temperatures that are set in the app or on the refrigerator
        self._custom_temp = target
        return HOT_WATER_MODE_CUSTOM

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        """Start heating to the temperature of the mode, or stop heating."""
        if operation_mode == self.current_operation:
            return
        if operation_mode == HOT_WATER_MODE_OFF:
            temperature = OFF_TEMP
        elif operation_mode == HOT_WATER_MODE_CUSTOM:
            temperature = self._custom_temp
        else:
            temperature = HOT_WATER_PRESETS[operation_mode]
        await self._async_set_erd_value(ErdCode.HOT_WATER_SET_TEMP, temperature)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Start heating to a temperature."""
        target_temp = kwargs.get(ATTR_TEMPERATURE)
        if target_temp is None:
            return
        if not self.min_temp <= target_temp <= self.max_temp:
            raise ServiceValidationError(
                f"Hot water temperature must be between {self.min_temp} and {self.max_temp} °F"
            )
        await self._async_set_erd_value(ErdCode.HOT_WATER_SET_TEMP, round(target_temp))

    @property
    def supported_features(self) -> WaterHeaterEntityFeature:  # pyright: ignore[reportIncompatibleVariableOverride]
        return GE_FRIDGE_SUPPORT

    @property
    def native_current_temperature(self) -> int | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the current temperature."""
        return self.hot_water_status.current_temp

    @property
    def native_target_temperature(self) -> int | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the target temperature, or None while heating is off."""
        return self.appliance.get_erd_value(ErdCode.HOT_WATER_SET_TEMP) or None

    @property
    def target_temperature_step(self) -> float | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the step of the target temperature.

        Home Assistant does not convert steps, so other units keep its default."""
        if self.hass.config.units.temperature_unit == UnitOfTemperature.FAHRENHEIT:
            return TEMP_STEP
        return None

    @property
    def min_temp(self) -> float:
        """Return the minimum temperature."""
        return TemperatureConverter.convert(MIN_TEMP, UnitOfTemperature.FAHRENHEIT, self.native_temperature_unit)

    @property
    def max_temp(self) -> float:
        """Return the maximum temperature."""
        max_temp = K_CUP_MAX_TEMP if self.supports_k_cups else MAX_TEMP
        return TemperatureConverter.convert(max_temp, UnitOfTemperature.FAHRENHEIT, self.native_temperature_unit)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:  # pyright: ignore[reportIncompatibleVariableOverride]
        status = self.hot_water_status
        data: dict[str, Any] = {}
        if status.status != ErdHotWaterStatus.NA:
            data["status"] = self._stringify(status.status)
        if self.supports_k_cups:
            data["pod_status"] = self._stringify(status.pod_status)
        if status.tank_full != ErdFullNotFull.NA:
            data["tank_status"] = self._stringify(status.tank_full)
        return data
