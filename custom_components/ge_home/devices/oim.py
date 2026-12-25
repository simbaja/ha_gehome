import logging

from gehomesdk import ErdApplianceType, ErdCode
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.helpers.entity import Entity

from ..entities import (
    ErdOnOffBoolConverter,
    GeErdBinarySensor,
    GeErdSelect,
    GeErdSensor,
    GeErdSwitch,
    GeOimLight,
    OimLightLevelOptionsConverter,
)
from .base import ApplianceApi

_LOGGER = logging.getLogger(__name__)


class OimApi(ApplianceApi):
    """API class for Opal Ice Maker objects"""
    APPLIANCE_TYPE = ErdApplianceType.OPAL_ICE_MAKER

    def get_all_entities(self) -> list[Entity]:
        base_entities = super().get_all_entities()

        oim_entities = [
            GeErdSensor(self, ErdCode.OIM_STATUS, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdBinarySensor(self, ErdCode.OIM_FILTER_STATUS, device_class_override=BinarySensorDeviceClass.PROBLEM, entity_category=EntityCategory.DIAGNOSTIC),            
            GeErdBinarySensor(self, ErdCode.OIM_NEEDS_DESCALING, device_class_override=BinarySensorDeviceClass.PROBLEM, entity_category=EntityCategory.DIAGNOSTIC),            
            GeOimLight(self, ErdCode.OIM_LIGHT_LEVEL),
            GeErdSelect(
                self,
                ErdCode.OIM_LIGHT_LEVEL,
                OimLightLevelOptionsConverter(),
                entity_category=EntityCategory.CONFIG,
                entity_registry_enabled_default=False,
            ),
            GeErdSwitch(self, ErdCode.OIM_POWER, bool_converter=ErdOnOffBoolConverter(), icon_on_override="mdi:power-on", icon_off_override="mdi:power-off"),
        ]

        entities = base_entities + oim_entities
        return entities
        
