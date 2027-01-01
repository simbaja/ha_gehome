from collections.abc import Mapping
from datetime import timedelta
import enum
from typing import Any

from gehomesdk import ErdCode, ErdCodeClass, ErdCodeType, ErdMeasurementUnits
from homeassistant.const import EntityCategory
from propcache.api import cached_property

from ...const import DOMAIN
from ...protocols import ApplianceApiProtocol
from .ge_entity import GeEntity

# Preferred state field on compound SDK namedtuples. Remaining fields
# are exposed as extra attributes on the sensor.
_COMPOUND_STATE_FIELDS = ("status", "raw_value")


def compound_state_field(value: object) -> str | None:
    """Return the field that should be the entity state, if any."""
    if value is None or isinstance(value, (enum.Enum, str, bytes, int, float, bool, timedelta)):
        return None
    asdict = getattr(value, "_asdict", None)
    if not callable(asdict):
        return None
    fields = asdict()
    if not isinstance(fields, Mapping):
        return None
    for name in _COMPOUND_STATE_FIELDS:
        if name in fields and fields[name] is not None:
            return name
    return None


class GeErdEntity(GeEntity):
    """Parent class for GE entities tied to a specific ERD"""

    def __init__(
        self,
        api: ApplianceApiProtocol,
        erd_code: ErdCodeType,
        erd_override: str | None = None,
        icon_override: str | None = None,
        device_class_override: str | None = None,
        entity_category: EntityCategory | None = None,
        entity_registry_enabled_default: bool = True,
    ):
        super().__init__(api)
        self._erd_code = api.appliance.translate_erd_code(erd_code)
        self._erd_code_class = api.appliance.get_erd_code_class(self._erd_code)
        self._erd_override = erd_override
        self._icon_override = icon_override
        self._device_class_override = device_class_override
        self._attr_entity_category = entity_category
        self._attr_entity_registry_enabled_default = entity_registry_enabled_default

        if not self._erd_code_class:
            self._erd_code_class = ErdCodeClass.GENERAL

    @property
    def erd_code(self) -> ErdCodeType:
        return self._erd_code

    @property
    def erd_code_class(self) -> ErdCodeClass:
        return self._erd_code_class

    @property
    def erd_string(self) -> str:
        erd_code = self.erd_code
        if isinstance(erd_code, ErdCode):
            return erd_code.name
        return erd_code

    @property
    def _short_name(self) -> str:
        """Name of the entity, without a device or identifier prefix."""
        erd_string = self.erd_string

        # override the name if specified
        if self._erd_override is not None:
            erd_string = self._erd_override

        return " ".join(erd_string.split("_")).title()

    @cached_property
    def name(self) -> str | None:
        return self._format_name(self._short_name)

    @cached_property
    def unique_id(self) -> str | None:
        return f"{DOMAIN}_{self.entity_identifier}_{self.erd_string.lower()}"

    def _stringify(self, value: Any, **kwargs: Any) -> str | None:
        """Stringify a value"""
        # Compound SDK values (e.g. FridgeWaterFilterStatus, FridgeModelInfo)
        # should display the primary field, not the whole object repr.
        field = compound_state_field(value)
        if field:
            value = getattr(value, field)

        # perform special processing before passing over to the default method
        if self.erd_code == ErdCode.CLOCK_TIME:
            return value.strftime("%H:%M:%S") if value else None
        if self.erd_code_class == ErdCodeClass.RAW_TEMPERATURE:
            return f"{value}"
        if self.erd_code_class == ErdCodeClass.NON_ZERO_TEMPERATURE:
            return f"{value}" if value else ""
        if self.erd_code_class == ErdCodeClass.TIMER or isinstance(value, timedelta):
            return str(value)[:-3] if value else "Off"
        if value is None:
            return None
        return self.appliance.stringify_erd_value(value, **kwargs)

    @property
    def _measurement_system(self) -> ErdMeasurementUnits | None:
        """
        Get the measurement system this appliance is using.  For now, uses the
        temperature unit if available, otherwise assumes imperial.
        """
        try:
            value = self.appliance.get_erd_value(ErdCode.TEMPERATURE_UNIT)
        except KeyError:
            return ErdMeasurementUnits.IMPERIAL
        return value

    def _get_icon(self):
        """Select an appropriate icon."""

        if self._icon_override:
            return self._icon_override
        if not isinstance(self.erd_code, ErdCode):
            return None
        if self.erd_code_class == ErdCodeClass.CLOCK:
            return "mdi:clock"
        if self.erd_code_class == ErdCodeClass.COUNTER:
            return "mdi:counter"
        if self.erd_code_class == ErdCodeClass.DOOR:
            return "mdi:door"
        if self.erd_code_class == ErdCodeClass.TIMER:
            return "mdi:timer-outline"
        if self.erd_code_class == ErdCodeClass.LOCK_CONTROL:
            return "mdi:lock-outline"
        if self.erd_code_class == ErdCodeClass.SABBATH_CONTROL:
            return "mdi:star-david"
        if self.erd_code_class == ErdCodeClass.COOLING_CONTROL:
            return "mdi:snowflake"
        if self.erd_code_class == ErdCodeClass.OVEN_SENSOR:
            return "mdi:stove"
        if self.erd_code_class == ErdCodeClass.FRIDGE_SENSOR:
            return "mdi:fridge-bottom"
        if self.erd_code_class == ErdCodeClass.FREEZER_SENSOR:
            return "mdi:fridge-top"
        if self.erd_code_class == ErdCodeClass.DISPENSER_SENSOR:
            return "mdi:cup-water"
        if self.erd_code_class == ErdCodeClass.DISHWASHER_SENSOR:
            return "mdi:dishwasher"
        if self.erd_code_class == ErdCodeClass.WATERFILTER_SENSOR:
            return "mdi:water"
        if self.erd_code_class == ErdCodeClass.LAUNDRY_SENSOR:
            return "mdi:washing-machine"
        if self.erd_code_class == ErdCodeClass.LAUNDRY_WASHER_SENSOR:
            return "mdi:washing-machine"
        if self.erd_code_class == ErdCodeClass.LAUNDRY_DRYER_SENSOR:
            return "mdi:tumble-dryer"          
        if self.erd_code_class == ErdCodeClass.ADVANTIUM_SENSOR:
            return "mdi:microwave"              
        if self.erd_code_class == ErdCodeClass.FLOW_RATE:
            return "mdi:water"   
        if self.erd_code_class == ErdCodeClass.LIQUID_VOLUME:
            return "mdi:water" 
        if self.erd_code_class == ErdCodeClass.AC_SENSOR:
            return "mdi:air-conditioner"    
        if self.erd_code_class == ErdCodeClass.TEMPERATURE_CONTROL:
            return "mdi:thermometer"   
        if self.erd_code_class == ErdCodeClass.FAN:
            return "mdi:fan"
        if self.erd_code_class == ErdCodeClass.LIGHT:
            return "mdi:lightbulb"   
        if self.erd_code_class == ErdCodeClass.OIM_SENSOR:
            return "mdi:snowflake"
        if self.erd_code_class == ErdCodeClass.WATERSOFTENER_SENSOR:
            return "mdi:water"     
        if self.erd_code_class == ErdCodeClass.CCM_SENSOR:
            return "mdi:coffee-maker" 
        if self.erd_code_class == ErdCodeClass.HUMIDITY:
            return "mdi:water-percent"
        if self.erd_code_class == ErdCodeClass.DEHUMIDIFIER_SENSOR:
            return "mdi:air-humidifier"

        return None
