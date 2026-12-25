import logging

from gehomesdk import ErdApplianceType, ErdCode
from gehomesdk.erd.values.ac import ErdSacSelfCleanSupport
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.helpers.entity import Entity

from ..entities import (
    ErdOnOffBoolConverter,
    GeErdBinarySensor,
    GeErdPropertyBinarySensor,
    GeErdSelect,
    GeErdSensor,
    GeErdSwitch,
    GeSacClimate,
    SacSelfCleanReminderOptionsConverter,
    TurboQuietModeOptionsConverter,
)
from .base import ApplianceApi

_LOGGER = logging.getLogger(__name__)


class SacApi(ApplianceApi):
    """API class for Split AC objects"""
    APPLIANCE_TYPE = ErdApplianceType.SPLIT_AIR_CONDITIONER

    def get_all_entities(self) -> list[Entity]:
        base_entities = super().get_all_entities()

        sac_entities: list[Entity] = [
            GeSacClimate(self),
            GeErdSensor(self, ErdCode.AC_TARGET_TEMPERATURE, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.AC_AMBIENT_TEMPERATURE, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.AC_FAN_SETTING, icon_override="mdi:fan", entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.AC_OPERATION_MODE, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSwitch(self, ErdCode.AC_POWER_STATUS, bool_converter=ErdOnOffBoolConverter(), icon_on_override="mdi:power-on", icon_off_override="mdi:power-off"),
        ]

        if self.has_erd_code(ErdCode.SAC_SLEEP_MODE):
            sac_entities.append(GeErdSwitch(self, ErdCode.SAC_SLEEP_MODE, bool_converter=ErdOnOffBoolConverter(), icon_on_override="mdi:sleep", icon_off_override="mdi:sleep-off", entity_category=EntityCategory.CONFIG))
        if self.has_erd_code(ErdCode.SAC_AUTO_SWING_MODE):
            sac_entities.append(GeErdSwitch(self, ErdCode.SAC_AUTO_SWING_MODE, bool_converter=ErdOnOffBoolConverter(), icon_on_override="mdi:arrow-decision-auto", icon_off_override="mdi:arrow-decision-auto-outline", entity_category=EntityCategory.CONFIG))


        if self.has_erd_code(ErdCode.AC_TURBO_QUIET_MODE):
            available_modes = self.try_get_erd_value(ErdCode.AC_AVAILABLE_TURBO_QUIET_MODES)
            sac_entities.append(
                GeErdSelect(
                    self,
                    ErdCode.AC_TURBO_QUIET_STATUS,
                    TurboQuietModeOptionsConverter(
                        has_turbo=available_modes.has_turbo if available_modes else True,
                        has_quiet=available_modes.has_quiet if available_modes else True,
                    ),
                    control_erd_code=ErdCode.AC_TURBO_QUIET_MODE,
                    icon_override="mdi:fan-speed-2",
                    entity_category=EntityCategory.CONFIG,
                )
            )

        self_clean_support = self.try_get_erd_value(ErdCode.SAC_SELF_CLEAN_SUPPORT)
        if self_clean_support != ErdSacSelfCleanSupport.NOT_SUPPORTED:
            if self.has_erd_code(ErdCode.SAC_SELF_CLEAN_STATUS):
                sac_entities.append(
                    GeErdSwitch(
                        self,
                        ErdCode.SAC_SELF_CLEAN_STATUS,
                        control_erd_code=ErdCode.SAC_SELF_CLEAN_REQUEST,
                        icon_on_override="mdi:shimmer",
                        icon_off_override="mdi:shimmer",
                        entity_category=EntityCategory.CONFIG,
                    )
                )
            if self.has_erd_code(ErdCode.SAC_SELF_CLEAN_OUTDOOR_TEMP_PERMITS):
                sac_entities.append(
                    GeErdBinarySensor(
                        self,
                        ErdCode.SAC_SELF_CLEAN_OUTDOOR_TEMP_PERMITS,
                        entity_category=EntityCategory.DIAGNOSTIC,
                    )
                )
            if self.has_erd_code(ErdCode.SAC_SELF_CLEAN_ALERT_COUNTDOWN):
                sac_entities.append(
                    GeErdSensor(
                        self,
                        ErdCode.SAC_SELF_CLEAN_ALERT_COUNTDOWN,
                        icon_override="mdi:timer-outline",
                        entity_category=EntityCategory.DIAGNOSTIC,
                    )
                )
            if self.has_erd_code(ErdCode.SAC_SELF_CLEAN_REMINDER_DURATION):
                sac_entities.append(
                    GeErdSelect(
                        self,
                        ErdCode.SAC_SELF_CLEAN_REMINDER_DURATION,
                        SacSelfCleanReminderOptionsConverter(),
                        icon_override="mdi:calendar-clock",
                        entity_category=EntityCategory.CONFIG,
                    )
                )
            if self.has_erd_code(ErdCode.SAC_ALERTS):
                sac_entities.append(
                    GeErdPropertyBinarySensor(
                        self,
                        ErdCode.SAC_ALERTS,
                        "self_clean_in_app_banner_alert",
                        icon_on_override="mdi:alert-circle",
                        device_class_override=BinarySensorDeviceClass.PROBLEM,
                        entity_category=EntityCategory.DIAGNOSTIC,
                    )
                )

        entities = base_entities + sac_entities
        return entities
        
