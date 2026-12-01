import logging
from typing import TYPE_CHECKING, Any

from gehomesdk import ErdCode, ErdCodeType, ErdMeasurementUnits, ErdOnOff
from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import ClimateEntityFeature, HVACMode
from homeassistant.const import (
    ATTR_TEMPERATURE,
    UnitOfTemperature,
)
from propcache.api import cached_property

from ...const import DOMAIN
from ...protocols import ApplianceApiProtocol
from .ge_erd_entity import GeEntity
from .native_temperature import NATIVE_TEMPERATURES
from .options_converter import OptionsConverter

_LOGGER = logging.getLogger(__name__)

#by default, we'll support target temp and fan mode (derived classes can override)
GE_CLIMATE_SUPPORT = (
    ClimateEntityFeature.TARGET_TEMPERATURE | 
    ClimateEntityFeature.FAN_MODE |
    ClimateEntityFeature.TURN_ON |
    ClimateEntityFeature.TURN_OFF
)

class GeClimate(GeEntity, ClimateEntity):
    """GE Climate Base Entity (Window AC, Portable AC, etc)"""
    def __init__(
        self, 
        api: ApplianceApiProtocol,
        hvac_mode_converter: OptionsConverter,
        fan_mode_converter: OptionsConverter,
        fan_only_fan_mode_converter: OptionsConverter | None = None,
        power_status_erd_code: ErdCodeType = ErdCode.AC_POWER_STATUS,
        current_temperature_erd_code: ErdCodeType = ErdCode.AC_AMBIENT_TEMPERATURE,
        target_temperature_erd_code: ErdCodeType = ErdCode.AC_TARGET_TEMPERATURE,
        hvac_mode_erd_code: ErdCodeType = ErdCode.AC_OPERATION_MODE,
        fan_mode_erd_code: ErdCodeType = ErdCode.AC_FAN_SETTING,
        target_heating_temperature_erd_code: ErdCodeType = ErdCode.AC_TARGET_HEATING_TEMPERATURE,

    ):
        super().__init__(api)
        self._hvac_mode_converter = hvac_mode_converter
        self._fan_mode_converter = fan_mode_converter
        self._fan_only_fan_mode_converter = (fan_only_fan_mode_converter 
            if fan_only_fan_mode_converter is not None 
            else fan_mode_converter
        )
        self._power_status_erd_code = api.appliance.translate_erd_code(power_status_erd_code)
        self._current_temperature_erd_code = api.appliance.translate_erd_code(current_temperature_erd_code)
        self._target_temperature_erd_code = api.appliance.translate_erd_code(target_temperature_erd_code)
        self._hvac_mode_erd_code = api.appliance.translate_erd_code(hvac_mode_erd_code)
        self._fan_mode_erd_code = api.appliance.translate_erd_code(fan_mode_erd_code)
        self._target_heating_temperature_erd_code = api.appliance.translate_erd_code(target_heating_temperature_erd_code)

        self._has_heat_erd_code = api.try_get_erd_value(self._target_heating_temperature_erd_code) is not None

    @cached_property
    def unique_id(self) -> str:
        return f"{DOMAIN}_{self.entity_identifier}_climate"

    @cached_property
    def name(self) -> str | None:
        return self._format_name("Climate")

    @property
    def icon(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return self._get_icon()

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return self.api.available
        
    @property
    def power_status_erd_code(self):
        return self._power_status_erd_code

    @property
    def target_temperature_erd_code(self):
        if self.hvac_mode == HVACMode.HEAT and self._has_heat_erd_code:
            return self._target_heating_temperature_erd_code
        return self._target_temperature_erd_code

    @property
    def current_temperature_erd_code(self):
        return self._current_temperature_erd_code
    
    @property
    def hvac_mode_erd_code(self):
        return self._hvac_mode_erd_code

    @property
    def fan_mode_erd_code(self):
        return self._fan_mode_erd_code

    @cached_property
    def native_temperature_unit(self):
        #appears to always be Fahrenheit internally, hardcode this
        return UnitOfTemperature.FAHRENHEIT
        #measurement_system = self.appliance.get_erd_value(ErdCode.TEMPERATURE_UNIT)
        #if measurement_system == ErdMeasurementUnits.METRIC:
        #    return UnitOfTemperature.CELSIUS
        #return UnitOfTempterature.FAHRENHEIT

    # Releases before 2026.11 only read the old names. Type checkers see the
    # 2026.11+ class, where those names are final.
    if not TYPE_CHECKING and not NATIVE_TEMPERATURES:

        @property
        def temperature_unit(self):
            return self.native_temperature_unit

        @property
        def current_temperature(self):
            return self.native_current_temperature

        @property
        def target_temperature(self):
            return self.native_target_temperature

    @cached_property
    def supported_features(self):
        return GE_CLIMATE_SUPPORT

    @property
    def is_on(self) -> bool:
        return self.appliance.get_erd_value(self.power_status_erd_code) == ErdOnOff.ON

    @property
    def native_target_temperature(self) -> float | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        measurement_system = self.appliance.get_erd_value(ErdCode.TEMPERATURE_UNIT)
        if measurement_system == ErdMeasurementUnits.METRIC:
            targ = float(self.appliance.get_erd_value(self.target_temperature_erd_code))
            targ = round( ((targ - 32.0) * (5/9)) / 2 ) * 2 
            return (9 * targ) / 5 + 32
        return float(self.appliance.get_erd_value(self.target_temperature_erd_code))

    @property
    def native_current_temperature(self) -> float | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        measurement_system = self.appliance.get_erd_value(ErdCode.TEMPERATURE_UNIT)
        if measurement_system == ErdMeasurementUnits.METRIC:
            current = float(self.appliance.get_erd_value(self.current_temperature_erd_code))
            current = round( (current - 32.0) * (5/9)) 
            return (9 * current) / 5 + 32
        return float(self.appliance.get_erd_value(self.current_temperature_erd_code))

    @cached_property
    def min_temp(self) -> float:
        return self._convert_temp(64)

    @cached_property
    def max_temp(self) -> float:
        return self._convert_temp(86)

    @property
    def hvac_mode(self) -> HVACMode | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        if not self.is_on:
            return HVACMode.OFF       
        try:
            hm = self._hvac_mode_converter.to_option_string(self.appliance.get_erd_value(self.hvac_mode_erd_code))
            return HVACMode(hm)
        except Exception:
            return None

    @cached_property
    def hvac_modes(self) -> list[HVACMode]:
        return [HVACMode.OFF] + [HVACMode(m) for m in self._hvac_mode_converter.options]

    @property
    def fan_mode(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        if self.hvac_mode == HVACMode.FAN_ONLY:
            return self._fan_only_fan_mode_converter.to_option_string(self.appliance.get_erd_value(self.fan_mode_erd_code))
        return self._fan_mode_converter.to_option_string(self.appliance.get_erd_value(self.fan_mode_erd_code))

    @property
    def fan_modes(self) -> list[str]:  # pyright: ignore[reportIncompatibleVariableOverride]
        if self.hvac_mode == HVACMode.FAN_ONLY:
            return self._fan_only_fan_mode_converter.options
        return self._fan_mode_converter.options

    async def async_set_hvac_mode(self, hvac_mode: str) -> None:
        _LOGGER.debug(f"Setting HVAC mode from {self.hvac_mode} to {hvac_mode}")
        if hvac_mode != self.hvac_mode:
            if hvac_mode == HVACMode.OFF:
                await self._async_set_erd_value(self.power_status_erd_code, ErdOnOff.OFF)
            else:
                #if it's not on, turn it on
                if not self.is_on:
                    await self._async_set_erd_value(self.power_status_erd_code, ErdOnOff.ON)

                #then set the mode
                await self._async_set_erd_value(
                    self.hvac_mode_erd_code, 
                    self._hvac_mode_converter.from_option_string(hvac_mode)
                )

                # Fan-only mode does not support Auto fan speed; coerce to a valid
                # fan-only speed so HA's fan_mode validation does not reject it.
                if hvac_mode == HVACMode.FAN_ONLY and self._fan_only_fan_mode_converter.options:
                    raw_fan = self.api.try_get_erd_value(self.fan_mode_erd_code)
                    current_fan = (
                        self._fan_mode_converter.to_option_string(raw_fan)
                        if raw_fan is not None
                        else None
                    )
                    if current_fan not in self._fan_only_fan_mode_converter.options:
                        default_fan = self._fan_only_fan_mode_converter.options[0]
                        await self._async_set_erd_value(
                            self.fan_mode_erd_code,
                            self._fan_only_fan_mode_converter.from_option_string(default_fan),
                        )

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        _LOGGER.debug(f"Setting Fan mode from {self.fan_mode} to {fan_mode}")
        if fan_mode != self.fan_mode:
            converter = (self._fan_only_fan_mode_converter 
                if self.hvac_mode == HVACMode.FAN_ONLY
                else self._fan_mode_converter
            )

            await self._async_set_erd_value(
                self.fan_mode_erd_code, 
                converter.from_option_string(fan_mode)
            )

    async def async_set_temperature(self, **kwargs: Any) -> None:
        #get the temperature if available
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        
        #convert to int (setting can only handle ints)
        temperature = int(temperature)

        _LOGGER.debug(f"Setting temperature from {self.native_target_temperature} to {temperature}")
        if self.native_target_temperature != temperature:
            await self._async_set_erd_value(self.target_temperature_erd_code, temperature)

    async def async_turn_on(self):
        await self._async_set_erd_value(self.power_status_erd_code, ErdOnOff.ON)

    async def async_turn_off(self):
        await self._async_set_erd_value(self.power_status_erd_code, ErdOnOff.OFF)

    def _convert_temp(self, temperature_f: int):
        if self.native_temperature_unit == UnitOfTemperature.FAHRENHEIT:
            return float(temperature_f)
        else:
            return (temperature_f - 32.0) * (5/9)

    def _get_icon(self) -> str | None:
        return "mdi:air-conditioner"
