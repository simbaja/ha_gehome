from typing import Any, cast

from gehomesdk import ErdCodeType, ErdDataType
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory
import magicattr  # pyright: ignore[reportMissingTypeStubs]
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from .ge_erd_sensor import GeErdSensor


class GeErdPropertySensor(GeErdSensor):
    """GE Entity for sensors"""
    def __init__(   
        self, 
        api: ApplianceApiProtocol, 
        erd_code: ErdCodeType, 
        erd_property: str, 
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
            erd_override=erd_override, 
            icon_override=icon_override, 
            device_class_override=device_class_override, 
            state_class_override=state_class_override,
            uom_override=uom_override,
            data_type_override=data_type_override,
            entity_category=entity_category,
            suggested_uom=suggested_uom,
            suggested_precision=suggested_precision,
            entity_registry_enabled_default=entity_registry_enabled_default,
        )
        self.erd_property = erd_property
        self._erd_property_cleansed = erd_property.replace(".","_").replace("[","_").replace("]","_")

    @cached_property
    def unique_id(self) -> str | None:
        return f"{super().unique_id}_{self._erd_property_cleansed}"

    @cached_property
    def name(self) -> str | None:
        base_string = super().name
        property_name = self._erd_property_cleansed.replace("_", " ").title()
        return f"{base_string} {property_name}"

    @cached_property
    def options(self) -> list[str] | None:
        """Return valid stringified options for enum-backed property sensors."""
        if self._has_non_enum_overrides() or self._data_type_override in (
            ErdDataType.INT,
            ErdDataType.FLOAT,
            ErdDataType.TIMESPAN,
        ):
            return None
        return self._get_enum_options(erd_property=self.erd_property)

    @property
    def native_value(self) -> str | float | int | None:
        try:
            value: Any = cast(
                Any,
                magicattr.get(  # pyright: ignore[reportUnknownMemberType]
                    self.appliance.get_erd_value(self.erd_code), self.erd_property
                ),
            )

            # if it's a numeric data type, return it directly
            if self._data_type in [ErdDataType.INT, ErdDataType.FLOAT]:
                return value

            if self._data_type == ErdDataType.TIMESPAN:
                return self._convert_timespan_value_from_device(value)

            # otherwise, return a stringified version
            # TODO: perhaps enhance so that there's a list of variables available
            #       for the stringify function to consume...
            return self._stringify(value, temp_units=self._temp_units)
        except KeyError:
            return None