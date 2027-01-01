from typing import Any, cast

from gehomesdk import ErdCodeType
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
import magicattr  # pyright: ignore[reportMissingTypeStubs]
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from .ge_erd_binary_sensor import GeErdBinarySensor


class GeErdPropertyBinarySensor(GeErdBinarySensor):
    """GE Entity for property binary sensors"""
    def __init__(
            self, 
            api: ApplianceApiProtocol, 
            erd_code: ErdCodeType, 
            erd_property: str, erd_override: str | None = None, 
            icon_on_override: str | None = None, 
            icon_off_override: str | None = None, 
            device_class_override: BinarySensorDeviceClass | None = None,
            entity_category: EntityCategory | None = None,
            entity_registry_enabled_default: bool = True,
        ):
        super().__init__(
            api,
            erd_code,
            erd_override,
            icon_on_override,
            icon_off_override,
            device_class_override,
            entity_category,
            entity_registry_enabled_default=entity_registry_enabled_default,
        )
        self.erd_property = erd_property
        self._erd_property_cleansed = erd_property.replace(".","_").replace("[","_").replace("]","_")

    @cached_property
    def unique_id(self) -> str | None:
        return f"{super().unique_id}_{self._erd_property_cleansed}"

    @property
    def _short_name(self) -> str:
        property_name = self._erd_property_cleansed.replace("_", " ").title()
        return f"{super()._short_name} {property_name}"
    
    @property
    def is_on(self) -> bool | None:
        """Return True if entity is on."""
        try:
            value: Any = cast(
                Any,
                magicattr.get(  # pyright: ignore[reportUnknownMemberType]
                    self.appliance.get_erd_value(self.erd_code), self.erd_property
                ),
            )
        except KeyError:
            return None
        return self._boolify(value)
