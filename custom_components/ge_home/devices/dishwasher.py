import logging

from gehomesdk import ErdApplianceType, ErdCode, ErdDataType, ErdRemoteCommand
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.helpers.entity import Entity

from ..entities import (
    GeDishDrawerRunStateSensor,
    GeDishwasherCommandButton,
    GeErdBinarySensor,
    GeErdNumber,
    GeErdPropertyBinarySensor,
    GeErdPropertySensor,
    GeErdSensor,
    GeErdTimerNumber,
)
from .base import ApplianceApi

_LOGGER = logging.getLogger(__name__)


def build_dishwasher_drawer_entities(
    api: ApplianceApi,
    *,
    reminders_erd: ErdCode,
    user_setting_erd: ErdCode,
    reminder_override: str | None = None,
    setting_override: str | None = None,
    run_state_override: str = "dishwasher_run_state",
) -> list[Entity]:
    """Build reminder and user-setting entities shared by single and dual dishwashers."""
    return [
        # Reminders (native binary sensors + legacy sensors disabled by default)
        GeErdPropertyBinarySensor(api, reminders_erd, "add_rinse_aid", erd_override=reminder_override, icon_on_override="mdi:shimmer", icon_off_override="mdi:shimmer", device_class_override=BinarySensorDeviceClass.PROBLEM, entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertyBinarySensor(api, reminders_erd, "clean_filter", erd_override=reminder_override, icon_on_override="mdi:dishwasher-alert", icon_off_override="mdi:dishwasher", device_class_override=BinarySensorDeviceClass.PROBLEM, entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertyBinarySensor(api, reminders_erd, "sanitized", erd_override=reminder_override, icon_on_override="mdi:silverware-clean", icon_off_override="mdi:silverware", entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertySensor(api, reminders_erd, "add_rinse_aid", erd_override=reminder_override, icon_override="mdi:shimmer", entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False),
        GeErdPropertySensor(api, reminders_erd, "clean_filter", erd_override=reminder_override, icon_override="mdi:dishwasher-alert", entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False),
        GeErdPropertySensor(api, reminders_erd, "sanitized", erd_override=reminder_override, icon_override="mdi:silverware-clean", entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False),

        # User Settings (boolean-like enums as binary sensors + legacy sensors disabled by default)
        GeErdPropertyBinarySensor(api, user_setting_erd, "mute", erd_override=setting_override, icon_on_override="mdi:volume-mute", icon_off_override="mdi:volume-high", entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertyBinarySensor(api, user_setting_erd, "lock_control", erd_override=setting_override, icon_on_override="mdi:lock", icon_off_override="mdi:lock-open-variant", entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertyBinarySensor(api, user_setting_erd, "sabbath", erd_override=setting_override, icon_on_override="mdi:star-david", icon_off_override="mdi:star-david", entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertyBinarySensor(api, user_setting_erd, "presoak", erd_override=setting_override, icon_on_override="mdi:water", icon_off_override="mdi:water-off", entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertyBinarySensor(api, user_setting_erd, "bottle_jet", erd_override=setting_override, icon_on_override="mdi:bottle-tonic-outline", icon_off_override="mdi:bottle-tonic-outline", entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertyBinarySensor(api, user_setting_erd, "rinse_aid", erd_override=setting_override, icon_on_override="mdi:shimmer", icon_off_override="mdi:shimmer", entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertySensor(api, user_setting_erd, "mute", erd_override=setting_override, icon_override="mdi:volume-mute", entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False),
        GeErdPropertySensor(api, user_setting_erd, "lock_control", erd_override=setting_override, icon_override="mdi:lock", entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False),
        GeErdPropertySensor(api, user_setting_erd, "sabbath", erd_override=setting_override, icon_override="mdi:star-david", entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False),
        GeErdPropertySensor(api, user_setting_erd, "cycle_mode", erd_override=setting_override, icon_override="mdi:state-machine", entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertySensor(api, user_setting_erd, "presoak", erd_override=setting_override, icon_override="mdi:water", entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False),
        GeErdPropertySensor(api, user_setting_erd, "bottle_jet", erd_override=setting_override, icon_override="mdi:bottle-tonic-outline", entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False),
        GeErdPropertySensor(api, user_setting_erd, "wash_temp", erd_override=setting_override, icon_override="mdi:coolant-temperature", entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertySensor(api, user_setting_erd, "rinse_aid", erd_override=setting_override, icon_override="mdi:shimmer", entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False),
        (
            GeDishDrawerRunStateSensor(api, user_setting_erd, erd_override=run_state_override)
            if api.is_fisher_paykel
            else GeErdPropertySensor(api, user_setting_erd, "dry_option", erd_override=setting_override, icon_override="mdi:fan", entity_category=EntityCategory.DIAGNOSTIC)
        ),
        GeErdPropertySensor(api, user_setting_erd, "wash_zone", erd_override=setting_override, icon_override="mdi:dock-top", entity_category=EntityCategory.DIAGNOSTIC),
        GeErdPropertySensor(api, user_setting_erd, "delay_hours", erd_override=setting_override, icon_override="mdi:clock-fast", device_class_override=SensorDeviceClass.DURATION, uom_override=UnitOfTime.HOURS, data_type_override=ErdDataType.INT, entity_category=EntityCategory.DIAGNOSTIC),
    ]


class DishwasherApi(ApplianceApi):
    """API class for dishwasher objects"""
    APPLIANCE_TYPE = ErdApplianceType.DISH_WASHER

    def get_all_entities(self) -> list[Entity]:
        base_entities = super().get_all_entities()

        dishwasher_entities: list[Entity] = [
            GeErdSensor(self, ErdCode.DISHWASHER_CYCLE_NAME),
            GeErdSensor(self, ErdCode.DISHWASHER_CYCLE_STATE, icon_override="mdi:state-machine"),
            GeErdSensor(self, ErdCode.DISHWASHER_OPERATING_MODE),
            GeErdNumber(self, ErdCode.DISHWASHER_PODS_REMAINING_VALUE, uom_override="pods", min_value=0, max_value=255, entity_category=EntityCategory.CONFIG),
            GeErdSensor(self, ErdCode.DISHWASHER_TIME_REMAINING, suggested_uom="h"),
            GeErdBinarySensor(self, ErdCode.DISHWASHER_DOOR_STATUS, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdBinarySensor(self, ErdCode.DISHWASHER_IS_CLEAN),

            *build_dishwasher_drawer_entities(
                self,
                reminders_erd=ErdCode.DISHWASHER_REMINDERS,
                user_setting_erd=ErdCode.DISHWASHER_USER_SETTING,
            ),

            #Cycle Counts
            GeErdPropertySensor(self, ErdCode.DISHWASHER_CYCLE_COUNTS, "started", icon_override="mdi:counter", data_type_override=ErdDataType.INT, state_class_override=SensorStateClass.TOTAL_INCREASING, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdPropertySensor(self, ErdCode.DISHWASHER_CYCLE_COUNTS, "completed", icon_override="mdi:counter", data_type_override=ErdDataType.INT, state_class_override=SensorStateClass.TOTAL_INCREASING, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdPropertySensor(self, ErdCode.DISHWASHER_CYCLE_COUNTS, "reset", icon_override="mdi:counter", data_type_override=ErdDataType.INT, state_class_override=SensorStateClass.TOTAL_INCREASING, entity_category=EntityCategory.DIAGNOSTIC)
        ]

        # check for remote command availability and add if present
        if self.has_erd_code(ErdCode.DISHWASHER_REMOTE_START_ENABLE):
            dishwasher_entities.extend(
                [
                    GeErdBinarySensor(self, ErdCode.DISHWASHER_REMOTE_START_ENABLE, entity_category=EntityCategory.DIAGNOSTIC),
                    GeDishwasherCommandButton(self, ErdCode.DISHWASHER_REMOTE_START_COMMAND, ErdRemoteCommand.START_RESUME),
                    GeDishwasherCommandButton(self, ErdCode.DISHWASHER_REMOTE_START_COMMAND, ErdRemoteCommand.PAUSE),
                    GeDishwasherCommandButton(self, ErdCode.DISHWASHER_REMOTE_START_COMMAND, ErdRemoteCommand.CANCEL)
                ]
            )

        # add delay start if supported
        if self.has_erd_code(ErdCode.DISHWASHER_DELAY_START_MINUTES):
            dishwasher_entities.append(
                GeErdTimerNumber(self, ErdCode.DISHWASHER_DELAY_START_MINUTES, min_value=0, max_value=1440)
            )

        if self.has_erd_code(ErdCode.DISHWASHER_LEAK_DETECTED):
            dishwasher_entities.append(
                GeErdBinarySensor(
                    self,
                    ErdCode.DISHWASHER_LEAK_DETECTED,
                    device_class_override=BinarySensorDeviceClass.MOISTURE,
                    entity_category=EntityCategory.DIAGNOSTIC,
                )
            )

        entities = base_entities + dishwasher_entities
        return entities
        
