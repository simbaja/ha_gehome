from collections.abc import Mapping
from datetime import timedelta
import enum
import logging
from typing import Any, cast

from gehomesdk import ErdCodeClass, ErdCodeType, ErdDataType
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from .ge_erd_entity import GeErdEntity, compound_state_field

_LOGGER = logging.getLogger(__name__)


def _attribute_value(value: Any) -> Any:
    """Return a JSON-serializable form of a compound SDK field.

    Home Assistant's JSON encoder converts ``set`` and ``tuple`` but not
    ``frozenset``, so a set-valued field (e.g. the espresso maker's supported
    brew types) made every state write for the entity fail, and with it the
    REST ``/api/states`` endpoint. Sets become a sorted list, and their enum
    members become their display names so the attribute stays readable.
    """
    if isinstance(value, (set, frozenset)):
        items = cast(set[Any] | frozenset[Any], value)
        ordered = sorted(
            items,
            key=lambda item: item.value if isinstance(item, enum.Enum) else item,
        )
        return [_set_member_value(item) for item in ordered]
    return value


def _set_member_value(item: Any) -> Any:
    """Return the display name of an enum set member, or the member itself."""
    if isinstance(item, enum.Enum):
        stringify = getattr(item, "stringify", None)
        if callable(stringify):
            name = stringify()
            if name is not None:
                return name
        return item.name
    return item

class GeErdSensor(GeErdEntity, SensorEntity):
    """GE Entity for sensors"""

    def __init__(
        self, 
        api: ApplianceApiProtocol, 
        erd_code: ErdCodeType, 
        erd_override: str | None = None, 
        icon_override: str | None = None, 
        device_class_override: SensorDeviceClass | None = None,
        state_class_override: SensorStateClass | None = None,
        uom_override: str | None = None,
        data_type_override: ErdDataType | None = None,
        entity_category: EntityCategory | None = None,
        suggested_uom: str | None = None,
        suggested_precision: int | None = None,
        entity_registry_enabled_default: bool = True,
    ):
        super().__init__(
            api,
            erd_code,
            erd_override,
            icon_override,
            device_class_override,
            entity_category,
            entity_registry_enabled_default=entity_registry_enabled_default,
        )
        self._uom_override = uom_override
        self._state_class_override = state_class_override
        self._data_type_override = data_type_override
        self._suggested_uom = suggested_uom
        self._suggested_precision = suggested_precision

    @property
    def icon(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().icon

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().available

    @property
    def native_value(self) -> str | int | float | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        try:
            value = self.appliance.get_erd_value(self.erd_code)

            # if it's a numeric data type, return it directly            
            if self._data_type in [ErdDataType.INT, ErdDataType.FLOAT]:
                return self._convert_numeric_value_from_device(value)

            if self._data_type == ErdDataType.TIMESPAN:
                return self._convert_timespan_value_from_device(value)

            # otherwise, return a stringified version
            # TODO: perhaps enhance so that there's a list of variables available
            #       for the stringify function to consume...
            return self._stringify(value, temp_units=self._temp_units)
        except (KeyError, ValueError):
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Expose remaining fields of compound SDK values as attributes."""
        # Property sensors already isolate a single field as their state.
        if getattr(self, "erd_property", None):
            return None

        try:
            value = self.appliance.get_erd_value(self.erd_code)
        except (KeyError, ValueError):
            return None

        state_field = compound_state_field(value)
        asdict = getattr(value, "_asdict", None)
        if not state_field or not callable(asdict):
            return None

        raw_fields = asdict()
        if not isinstance(raw_fields, Mapping):
            return None
        fields = cast(Mapping[str, Any], raw_fields)

        return {
            name: _attribute_value(field_value)
            for name, field_value in fields.items()
            if name != state_field and field_value is not None
        }

    @cached_property
    def native_unit_of_measurement(self) -> str | None:
        return self._get_uom()

    @cached_property
    def suggested_unit_of_measurement(self) -> str | None:
        return self._suggested_uom

    @cached_property
    def suggested_display_precision(self) -> int | None:
        return self._suggested_precision

    def _has_non_enum_overrides(self) -> bool:
        """Return True if explicit overrides preclude SensorDeviceClass.ENUM."""
        return (
            self._device_class_override is not None
            or self._uom_override is not None
            or self._suggested_uom is not None
            or self._state_class_override is not None
        )

    def _get_enum_options(self, erd_property: str | None = None) -> list[str] | None:
        """Fetch deduplicated enum options from the appliance, if available."""
        try:
            temp_units = self._temp_units
        except AttributeError:
            temp_units = None

        options = self.appliance.get_erd_code_options(
            self.erd_code, erd_property=erd_property, temp_units=temp_units
        )
        return options if isinstance(options, list) and options else None

    @cached_property
    def options(self) -> list[str] | None:
        """Return valid stringified options for enum-backed ERD sensors."""
        if (
            getattr(self, "erd_property", None) is not None
            or self._has_non_enum_overrides()
            or self._data_type != ErdDataType.ENUM
        ):
            return None
        return self._get_enum_options()

    @cached_property
    def state_class(self) -> SensorStateClass | None:
        return self._get_state_class()
    
    @cached_property
    def device_class(self) -> SensorDeviceClass | None:
        # Use GeEntity’s logic, but adapt to HA’s SensorDeviceClass expectations
        dc = super(GeErdEntity, self).device_class  # call GeEntity version

        if isinstance(dc, str):
            try:
                return SensorDeviceClass(dc)
            except ValueError:
                return None

        return dc    

    @property
    def _data_type(self) -> ErdDataType:
        if self._data_type_override is not None:
            return self._data_type_override

        return self.appliance.get_erd_code_data_type(self.erd_code)

    @property
    def _temp_units(self) -> str | None:
        #based on testing, all API values are in Fahrenheit, so we'll redefine
        #this property to be the configured temperature unit and set the native
        #unit differently
        return self.api.hass.config.units.temperature_unit

        #if self._measurement_system == ErdMeasurementUnits.METRIC:
        #    return UnitOfTemperature.CELSIUS
        #return UnitOfTemperature.FAHRENHEIT

    def _convert_timespan_value_from_device(self, value: object) -> float:
        """Convert to expected data type"""

        if value is None:
            return 0
        if not isinstance(value, timedelta):
            raise ValueError(f"Expected timedelta, got {type(value)}")
        return value.total_seconds()

    def _convert_numeric_value_from_device(self, value: int | float) -> int | float:
        """Convert to expected data type"""

        if self._data_type == ErdDataType.INT:
            return round(value)
        return value

    def _get_uom(self):
        """Select appropriate units"""
        
        #if we have an override, just use it
        if self._uom_override:
            return self._uom_override

        if (
            self.erd_code_class
            in [ErdCodeClass.RAW_TEMPERATURE, ErdCodeClass.NON_ZERO_TEMPERATURE]
            or self.device_class == SensorDeviceClass.TEMPERATURE
        ):
            #NOTE: it appears that the API only sets temperature in Fahrenheit,
            #so we'll hard code this UOM instead of using the device configured
            #settings
            return UnitOfTemperature.FAHRENHEIT
        if (
            self.erd_code_class == ErdCodeClass.BATTERY
            or self.device_class == SensorDeviceClass.BATTERY
        ):
            return "%"
        if self.erd_code_class == ErdCodeClass.PERCENTAGE:
            return "%"
        if self.device_class == SensorDeviceClass.POWER_FACTOR:
            return "%"
        if self.erd_code_class == ErdCodeClass.HUMIDITY:
            return "%"
        if self.erd_code_class == ErdCodeClass.FLOW_RATE:
            #if self._measurement_system == ErdMeasurementUnits.METRIC:
            #    return "lpm"
            return "gpm" 
        if self.erd_code_class == ErdCodeClass.LIQUID_VOLUME:       
            #if self._measurement_system == ErdMeasurementUnits.METRIC:
            #    return "l"
            return "gal"
        if (
            self.erd_code_class == ErdCodeClass.TIMER
            or self._data_type == ErdDataType.TIMESPAN
        ):
            return "s"
        return None

    def _get_device_class(self) -> str | None:
        if self._device_class_override:
            return self._device_class_override
        if self.erd_code_class in [
            ErdCodeClass.RAW_TEMPERATURE,
            ErdCodeClass.NON_ZERO_TEMPERATURE,
        ]:
            return SensorDeviceClass.TEMPERATURE
        if self.erd_code_class == ErdCodeClass.BATTERY:
            return SensorDeviceClass.BATTERY
        if self.erd_code_class == ErdCodeClass.POWER:
            return SensorDeviceClass.POWER
        if self.erd_code_class == ErdCodeClass.ENERGY:
            return SensorDeviceClass.ENERGY
        if self.erd_code_class == ErdCodeClass.HUMIDITY:
            return SensorDeviceClass.HUMIDITY
        if (
            self.erd_code_class == ErdCodeClass.TIMER
            or self._data_type == ErdDataType.TIMESPAN
        ):
            return SensorDeviceClass.DURATION
        if self.options is not None:
            return SensorDeviceClass.ENUM

        return None

    def _get_state_class(self) -> SensorStateClass | None:
        if self._state_class_override:
            return self._state_class_override

        if self.device_class in [
            SensorDeviceClass.TEMPERATURE,
            SensorDeviceClass.BATTERY,
        ]:
            return SensorStateClass.MEASUREMENT
        if self.erd_code_class in [ErdCodeClass.FLOW_RATE, ErdCodeClass.PERCENTAGE, ErdCodeClass.HUMIDITY]:
            return SensorStateClass.MEASUREMENT
        if self.erd_code_class in [ErdCodeClass.LIQUID_VOLUME]:
            return SensorStateClass.TOTAL_INCREASING
        
        return None

    async def set_value(self, value: object) -> None:
        """Sets the ERD value, assumes that the data type is correct"""
        await self._async_set_erd_value(self.erd_code, value)
