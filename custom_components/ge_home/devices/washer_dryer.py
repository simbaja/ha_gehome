import logging

from gehomesdk import ErdApplianceType, ErdCode
from homeassistant.const import EntityCategory
from homeassistant.helpers.entity import Entity

from ..entities import GeErdBinarySensor, GeErdSensor, GeErdTimerNumber
from ..entities.laundry.ge_washer_cycle_button import GeWasherCycleButton
from .dryer import DryerApi
from .washer import WasherApi

_LOGGER = logging.getLogger(__name__)

class WasherDryerApi(WasherApi, DryerApi):
    """API class for washer/dryer objects"""
    APPLIANCE_TYPE = ErdApplianceType.COMBINATION_WASHER_DRYER

    def get_all_entities(self) -> list[Entity]:
        base_entities = self.get_base_entities()
        
        common_entities: list[Entity] = [
            GeErdSensor(self, ErdCode.LAUNDRY_MACHINE_STATE, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.LAUNDRY_CYCLE),
            GeErdSensor(self, ErdCode.LAUNDRY_SUB_CYCLE),
            GeErdBinarySensor(self, ErdCode.LAUNDRY_END_OF_CYCLE),
            GeErdSensor(self, ErdCode.LAUNDRY_TIME_REMAINING, suggested_uom="min"),
            GeErdSensor(self, ErdCode.LAUNDRY_DELAY_TIME_REMAINING, suggested_uom="h"),
            GeErdBinarySensor(self, ErdCode.LAUNDRY_DOOR, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdBinarySensor(self, ErdCode.LAUNDRY_REMOTE_STATUS, entity_category=EntityCategory.DIAGNOSTIC),
            GeWasherCycleButton(self),
        ]

        washer_entities = self.get_washer_entities()
        dryer_entities = self.get_dryer_entities()

        if self.has_erd_code(ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL):
            common_entities.append(
                GeErdTimerNumber(
                    self,
                    ErdCode.LAUNDRY_DELAY_TIME_REMAINING,
                    erd_override="laundry_delay_start_minutes",
                    control_erd_code=ErdCode.LAUNDRY_REMOTE_DELAY_CONTROL,
                    min_value=0,
                    max_value=1440,
                    entity_category=EntityCategory.CONFIG,
                )
            )

        entities = base_entities + common_entities + washer_entities + dryer_entities
        return entities

