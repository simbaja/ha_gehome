import logging

from gehomesdk import ErdApplianceType, ErdCode
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.helpers.entity import Entity

from ..entities import (
    GeErdBinarySensor,
    GeErdPropertySensor,
    GeErdSensor,
    GeErdShutoffPositionSelect,
    GeWaterSoftenerValve,
)
from .base import ApplianceApi

_LOGGER = logging.getLogger(__name__)


class WaterSoftenerApi(ApplianceApi):
    """API class for water softener objects"""

    APPLIANCE_TYPE = ErdApplianceType.WATER_SOFTENER

    def get_all_entities(self) -> list[Entity]:
        base_entities = super().get_all_entities()

        ws_entities = [
            GeErdBinarySensor(self, ErdCode.WH_FILTER_MANUAL_MODE, icon_on_override="mdi:human", icon_off_override="mdi:robot", entity_category=EntityCategory.DIAGNOSTIC),
            GeErdPropertySensor(self, ErdCode.WH_FILTER_FLOW_RATE, "flow_rate", entity_category=EntityCategory.DIAGNOSTIC),
            GeErdBinarySensor(self, ErdCode.WH_FILTER_FLOW_ALERT, device_class_override=BinarySensorDeviceClass.MOISTURE, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.WH_FILTER_DAY_USAGE, device_class_override=SensorDeviceClass.WATER, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.WH_SOFTENER_ERROR_CODE, icon_override="mdi:alert-circle", entity_category=EntityCategory.DIAGNOSTIC),
            GeErdBinarySensor(self, ErdCode.WH_SOFTENER_LOW_SALT, icon_on_override="mdi:alert", icon_off_override="mdi:grain", device_class_override=BinarySensorDeviceClass.PROBLEM, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.WH_SOFTENER_SHUTOFF_VALVE_STATE, icon_override="mdi:state-machine", entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.WH_SOFTENER_SALT_LIFE_REMAINING, icon_override="mdi:calendar-clock", entity_category=EntityCategory.DIAGNOSTIC),
            GeWaterSoftenerValve(self),
            GeErdShutoffPositionSelect(
                self,
                ErdCode.WH_SOFTENER_SHUTOFF_VALVE_CONTROL,
                entity_registry_enabled_default=False,
            ),
        ]
        entities = base_entities + ws_entities
        return entities
