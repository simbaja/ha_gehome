from gehomesdk import ErdCodeClass, ErdCodeType
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from .ge_erd_entity import GeErdEntity


class GeErdBinarySensor(GeErdEntity, BinarySensorEntity):
    """GE Entity for binary sensors"""

    def __init__(
            self, 
            api: ApplianceApiProtocol, 
            erd_code: ErdCodeType, 
            erd_override: str | None = None, 
            icon_on_override: str | None = None, 
            icon_off_override: str | None = None, 
            device_class_override: BinarySensorDeviceClass | None = None,
            entity_category: EntityCategory | None = None
        ):
        super().__init__(api, erd_code, erd_override, icon_on_override, device_class_override, entity_category)
        self._icon_on_override = icon_on_override
        self._icon_off_override = icon_off_override

    @property
    def icon(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().icon

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().available

    @property
    def is_on(self) -> bool | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return True if entity is on."""
        return self._boolify(self.appliance.get_erd_value(self.erd_code))
    
    @cached_property
    def device_class(self) -> BinarySensorDeviceClass | None:
        # Use GeEntity’s logic, but adapt to HA’s BinarySensorDeviceClass expectations
        dc = super(GeErdEntity, self).device_class  # call GeEntity version

        if isinstance(dc, str):
            try:
                return BinarySensorDeviceClass(dc)
            except ValueError:
                return None

        return dc

    def _get_icon(self):
        if self._icon_on_override and self.is_on:
            return self._icon_on_override
        if self._icon_off_override and not self.is_on:
            return self._icon_off_override

        if self._erd_code_class == ErdCodeClass.DOOR or self.device_class == "door":
            return "mdi:door-open" if self.is_on else "mdi:door-closed"

        return super()._get_icon()

    def _get_device_class(self) -> str | None:
        if self._device_class_override:
            return self._device_class_override
        if self._erd_code_class == ErdCodeClass.DOOR:
            return "door"
        return None
