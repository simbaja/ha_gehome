import logging

from gehomesdk import ErdApplianceType, ErdCode, ErdRemoteCommand
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.helpers.entity import Entity

from ..entities import (
    GeDishwasherCommandButton,
    GeDishwasherErrorActiveBinarySensor,
    GeErdBinarySensor,
    GeErdPropertyBinarySensor,
    GeErdPropertySensor,
    GeErdSensor,
)
from .base import ApplianceApi
from .dishwasher import build_dishwasher_drawer_entities

_LOGGER = logging.getLogger(__name__)


class DualDishwasherApi(ApplianceApi):
    """API class for dual dishwasher objects"""
    APPLIANCE_TYPE = ErdApplianceType.DUAL_DISH_WASHER

    def get_all_entities(self) -> list[Entity]:
        base_entities = super().get_all_entities()

        lower_entities: list[Entity] = [
            GeErdSensor(self, ErdCode.DISHWASHER_CYCLE_STATE, erd_override="lower_cycle_state", icon_override="mdi:state-machine"),
            GeErdSensor(self, ErdCode.DISHWASHER_TIME_REMAINING, erd_override="lower_time_remaining", suggested_uom="h"),
            GeErdBinarySensor(self, ErdCode.DISHWASHER_DOOR_STATUS, erd_override="lower_door_status", entity_category=EntityCategory.DIAGNOSTIC),

            *build_dishwasher_drawer_entities(
                self,
                reminders_erd=ErdCode.DISHWASHER_REMINDERS,
                user_setting_erd=ErdCode.DISHWASHER_USER_SETTING,
                reminder_override="lower_reminder",
                setting_override="lower_setting",
                run_state_override="lower_run_state",
            ),

            #Errors
            GeErdPropertySensor(self, ErdCode.DISHWASHER_ERROR, "id", erd_override="lower_error_code", icon_override="mdi:dishwasher-alert", entity_category=EntityCategory.DIAGNOSTIC),
            GeDishwasherErrorActiveBinarySensor(self, ErdCode.DISHWASHER_ERROR, erd_override="lower_error_active"),
        ]

        upper_entities: list[Entity] = [
            GeErdSensor(self, ErdCode.DISHWASHER_UPPER_CYCLE_STATE, erd_override="upper_cycle_state", icon_override="mdi:state-machine"),
            GeErdSensor(self, ErdCode.DISHWASHER_UPPER_TIME_REMAINING, erd_override="upper_time_remaining", suggested_uom="h"),
            GeErdBinarySensor(self, ErdCode.DISHWASHER_UPPER_DOOR_STATUS, erd_override="upper_door_status", entity_category=EntityCategory.DIAGNOSTIC),

            *build_dishwasher_drawer_entities(
                self,
                reminders_erd=ErdCode.DISHWASHER_UPPER_REMINDERS,
                user_setting_erd=ErdCode.DISHWASHER_UPPER_USER_SETTING,
                reminder_override="upper_reminder",
                setting_override="upper_setting",
                run_state_override="upper_run_state",
            ),

            #Errors
            GeErdPropertySensor(self, ErdCode.DISHWASHER_UPPER_ERROR, "id", erd_override="upper_error_code", icon_override="mdi:dishwasher-alert", entity_category=EntityCategory.DIAGNOSTIC),
            GeDishwasherErrorActiveBinarySensor(self, ErdCode.DISHWASHER_UPPER_ERROR, erd_override="upper_error_active"),
        ]

        # Remote commands are always supported, enabled by a physical button per tub, disabled when the tub is opened (lower)
        if True:
            lower_entities.extend(
                [
                    GeErdPropertyBinarySensor(self, ErdCode.DISHWASHER_USER_SETTING, "wifi_enabled", erd_override="lower_remote_command_enable", icon_off_override="mdi:wifi-off", icon_on_override="mdi:wifi", device_class_override=BinarySensorDeviceClass.CONNECTIVITY),
                    GeDishwasherCommandButton(self, ErdCode.DISHWASHER_REMOTE_START_COMMAND, ErdRemoteCommand.START_RESUME, erd_override="lower_remote_command"),
                    GeDishwasherCommandButton(self, ErdCode.DISHWASHER_REMOTE_START_COMMAND, ErdRemoteCommand.PAUSE, erd_override="lower_remote_command"),
                    GeDishwasherCommandButton(self, ErdCode.DISHWASHER_REMOTE_START_COMMAND, ErdRemoteCommand.CANCEL, erd_override="lower_remote_command")
                ]
            )

        # Remote commands are always supported, enabled by a physical button per tub, disabled when the tub is opened (upper)
        if True:
            upper_entities.extend(
                [
                    GeErdPropertyBinarySensor(self, ErdCode.DISHWASHER_UPPER_USER_SETTING, "wifi_enabled", erd_override="upper_remote_command_enable", icon_off_override="mdi:wifi-off", icon_on_override="mdi:wifi", device_class_override=BinarySensorDeviceClass.CONNECTIVITY),
                    GeDishwasherCommandButton(self, ErdCode.DISHWASHER_UPPER_REMOTE_START_COMMAND, ErdRemoteCommand.START_RESUME, erd_override="upper_remote_command"),
                    GeDishwasherCommandButton(self, ErdCode.DISHWASHER_UPPER_REMOTE_START_COMMAND, ErdRemoteCommand.PAUSE, erd_override="upper_remote_command"),
                    GeDishwasherCommandButton(self, ErdCode.DISHWASHER_UPPER_REMOTE_START_COMMAND, ErdRemoteCommand.CANCEL, erd_override="upper_remote_command")
                ]
            )

        entities = base_entities + lower_entities + upper_entities
        return entities
        
