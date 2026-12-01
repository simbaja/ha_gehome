import logging

from gehomesdk import ErdCodeClass, ErdCodeType, ErdDataType
from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from .ge_erd_entity import GeErdEntity

_LOGGER = logging.getLogger(__name__)

class GeErdNumber(GeErdEntity, NumberEntity):
    """GE Entity for numbers"""

    def __init__(
        self, 
        api: ApplianceApiProtocol, 
        erd_code: ErdCodeType, 
        erd_override: str | None = None, 
        icon_override: str | None = None, 
        device_class_override: str | None = None,
        uom_override: str | None = None,
        data_type_override: ErdDataType | None = None,
        min_value: float = 1,
        max_value: float = 100,
        step_value: float = 1,
        mode: NumberMode = NumberMode.AUTO,
        entity_category: EntityCategory | None = None,
        control_erd_code: ErdCodeType | None = None,
    ):
        super().__init__(api, erd_code, erd_override, icon_override, device_class_override, entity_category)
        self._control_erd_code = (
            api.appliance.translate_erd_code(control_erd_code)
            if control_erd_code is not None
            else self.erd_code
        )
        self._uom_override = uom_override
        self._data_type_override = data_type_override
        self._native_min_value = min_value
        self._native_max_value = max_value
        self._native_step = step_value
        self._mode = mode

    @property
    def icon(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().icon

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().available

    @property
    def native_value(self) -> float | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        try:
            value = self.appliance.get_erd_value(self.erd_code)
            return self._convert_value_from_device(value)
        except KeyError:
            return None

    @cached_property
    def native_unit_of_measurement(self) -> str | None:
        return self._get_uom()

    @property
    def _data_type(self) -> ErdDataType:
        if self._data_type_override is not None:
            return self._data_type_override

        return self.appliance.get_erd_code_data_type(self.erd_code)

    @cached_property
    def native_min_value(self) -> float:
        return self._native_min_value

    @cached_property
    def native_max_value(self) -> float:
        return self._native_max_value

    @cached_property
    def native_step(self) -> float:
        return self._native_step

    @cached_property
    def mode(self) -> NumberMode:
        return self._mode
    
    @cached_property
    def device_class(self) -> NumberDeviceClass | None:
        # Use GeEntity’s logic, but adapt to HA’s NumberDeviceClass expectations
        dc = super(GeErdEntity, self).device_class  # call GeEntity version

        if isinstance(dc, str):
            try:
                return NumberDeviceClass(dc)
            except ValueError:
                return None

        return dc    

    def _convert_value_from_device(self, value: object) -> float | None:
        """Convert to expected data type"""
        try:
            if not isinstance(value, (int, float)):
                return None
            if self._data_type == ErdDataType.INT:
                return float(round(value))
            return float(value)
        except Exception:
            return None

    def _get_uom(self):
        """Select appropriate units"""
        
        #if we have an override, just use it
        if self._uom_override:
            return self._uom_override

        if self.device_class == NumberDeviceClass.TEMPERATURE:
            #NOTE: it appears that the API only sets temperature in Fahrenheit,
            #so we'll hard code this UOM instead of using the device configured
            #settings
            return UnitOfTemperature.FAHRENHEIT
        
        return None

    def _get_device_class(self) -> str | None:
        if self._device_class_override:
            return self._device_class_override
        
        if self.erd_code_class in [
            ErdCodeClass.RAW_TEMPERATURE,
            ErdCodeClass.NON_ZERO_TEMPERATURE,
        ]:
            return NumberDeviceClass.TEMPERATURE

        return None

    @property
    def control_erd_code(self) -> ErdCodeType:
        """Return the ERD code written when setting this number."""
        return self._control_erd_code

    async def async_set_native_value(self, value: float) -> None:
        """Sets the ERD value, assumes that the data type is correct"""
        target: int | float = round(value) if self._data_type == ErdDataType.INT else value
        await self._async_set_erd_value(self.control_erd_code, target)
