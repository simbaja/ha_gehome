"""GE Home Sensor Entities - Fridge"""
import logging
from typing import Any

from gehomesdk import (
    ErdCode,
    ErdCodeType,
    ErdDoorStatus,
    ErdFilterStatus
)

from .const import *
from .ge_abstract_fridge import (
    ATTR_DOOR_STATUS,
    HEATER_TYPE_FRIDGE, 
    OP_MODE_TURBO_COOL,
    GeAbstractFridge
)

_LOGGER = logging.getLogger(__name__)

class GeFridge(GeAbstractFridge):


    @property
    def heater_type(self) -> str:
        return HEATER_TYPE_FRIDGE
    
    @property
    def icon(self) -> str | None:
        return "mdi:fridge-bottom"   
    
    @property
    def turbo_erd_code(self) -> ErdCodeType:
        return ErdCode.TURBO_COOL_STATUS

    @property
    def turbo_mode(self) -> str:
        return OP_MODE_TURBO_COOL

    @property
    def other_state_attrs(self) -> dict[str, Any]:
        if(self.api.has_erd_code(ErdCode.WATER_FILTER_STATUS)):
            filter_value = self.appliance.get_erd_value(ErdCode.WATER_FILTER_STATUS)
            filter_status = getattr(filter_value, "status", filter_value)
            if filter_status == ErdFilterStatus.NA:
                return {}
            return {"water_filter_status": self._stringify(filter_status)}
        return {}

    @property
    def door_state_attrs(self) -> dict[str, Any]:
        """Get state attributes for the doors."""
        try:
            data: dict[str, str] = {}
            door_status = self.door_status
            if not door_status:
                return {}
            door_right = door_status.fridge_right
            door_left = door_status.fridge_left
            drawer = door_status.drawer

            if door_right and door_right != ErdDoorStatus.NA:
                data["right_door"] = door_status.fridge_right.name.title()
            if door_left and door_left != ErdDoorStatus.NA:
                data["left_door"] = door_status.fridge_left.name.title()
            if drawer and drawer != ErdDoorStatus.NA:
                data["drawer"] = door_status.drawer.name.title()

            if data:
                all_closed = all(v == "Closed" for v in data.values())
                data[ATTR_DOOR_STATUS] = "Closed" if all_closed else "Open"

            return data
        except:
            _LOGGER.debug("Device does not report door status.")
            return {}
