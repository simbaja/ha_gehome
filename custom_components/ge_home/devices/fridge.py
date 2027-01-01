from enum import Enum
import logging
from typing import Any

from gehomesdk import (
    ErdApplianceType,
    ErdCode,
    ErdCodeType,
    ErdConvertableDrawerMode,
    ErdDataType,
    ErdDoorStatus,
    ErdFilterStatus,
    ErdHotWaterStatus,
    ErdOnOff,
    ErdPresent,
    FridgeAlertNotifications,
    FridgeDoorStatus,
    FridgeIceBucketStatus,
    FridgeModelInfo,
    FridgeSetPointLimits,
    FridgeSetPoints,
    HotWaterStatus,
    IceMakerControlStatus,
)
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime, UnitOfVolume
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.entity import Entity

from ..const import DOMAIN

# This block is now split to import from the correct sub-folders
from ..entities import (
    ErdOnOffBoolConverter,
    GeErdBinarySensor,
    GeErdEntity,
    GeErdLight,
    GeErdPropertyBinarySensor,
    GeErdPropertySensor,
    GeErdSelect,
    GeErdSensor,
    GeErdSwitch,
)
from ..entities.fridge import (
    ConvertableDrawerModeOptionsConverter,
    GeDispenser,
    GeFreezer,
    GeFridge,
    GeFridgeAllIceControlSwitch,
    GeFridgeDoorsBinarySensor,
    GeFridgeIceBucketBinarySensor,
    GeFridgeIceControlSwitch,
    GeFridgeWaterFilterPropertySensor,
    GeFridgeWaterFilterStatusSensor,
    GeKCupSwitch,
)
from .base import ApplianceApi

_LOGGER = logging.getLogger(__name__)


class FridgePart(Enum):
    """A part of the refrigerator that is a child device of the appliance.

    The fresh food compartment is not a part. It belongs to the refrigerator
    device itself, together with everything that concerns the whole appliance.

    The value is the suffix of the child device's identifier, so it must not
    change."""

    FREEZER = "freezer"
    ICE_MAKER = "ice_maker"
    WATER_DISPENSER = "water_dispenser"


_PART_NAMES: dict[FridgePart, str] = {
    FridgePart.FREEZER: "Freezer",
    FridgePart.ICE_MAKER: "Ice Maker",
    FridgePart.WATER_DISPENSER: "Water Dispenser",
}

# ERDs that concern a single part
_ERD_PARTS: dict[ErdCodeType, FridgePart] = {
    ErdCode.TURBO_FREEZE_STATUS: FridgePart.FREEZER,
    ErdCode.FRIDGE_FREEZER_DOOR_1_STATUS: FridgePart.FREEZER,
    ErdCode.ICE_MAKER_CONTROL: FridgePart.ICE_MAKER,
    ErdCode.ICE_MAKER_BUCKET_STATUS: FridgePart.ICE_MAKER,
    ErdCode.FRIDGE_ICE_BOOST: FridgePart.ICE_MAKER,
    ErdCode.WATER_FILTER_STATUS: FridgePart.WATER_DISPENSER,
    ErdCode.HOT_WATER_IN_USE: FridgePart.WATER_DISPENSER,
    ErdCode.HOT_WATER_SET_TEMP: FridgePart.WATER_DISPENSER,
    ErdCode.HOT_WATER_STATUS: FridgePart.WATER_DISPENSER,
    ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE: FridgePart.WATER_DISPENSER,
    ErdCode.FRIDGE_AUTOFILL_PITCHER_PRESENT: FridgePart.WATER_DISPENSER,
    ErdCode.FRIDGE_AUTOFILL_PITCHER_FULL: FridgePart.WATER_DISPENSER,
    ErdCode.FRIDGE_HYDRATION_STATION_TOTAL_CONSUMPTION: FridgePart.WATER_DISPENSER,
}

# ERDs that report both compartments, with a property for each
_COMPARTMENT_ERDS: frozenset[ErdCodeType] = frozenset(
    {
        ErdCode.CURRENT_TEMPERATURE,
        ErdCode.DOOR_STATUS,
        ErdCode.SETPOINT_LIMITS,
        ErdCode.TEMPERATURE_SETTING,
    }
)
_FREEZER_PROPERTIES = frozenset({"freezer", "freezer_min", "freezer_max"})

# Shorter native names, by default name. The device already says which part an
# entity belongs to; None leaves only the name of the device.
_NATIVE_NAMES: dict[str, str | None] = {
    "Door Status Any Open": "All Doors",
    "Door Status Fridge": "Doors",
    "Turbo Cool Status": "Turbo Cool",
    "Turbo Freeze Status": "Turbo Freeze",
    "Ice Makers": None,
    "Ice Maker Control Freezer": "Freezer",
    "Ice Maker Control Status Fridge": "Refrigerator Status",
    "Ice Maker Control Status Freezer": "Freezer Status",
    "Ice Bucket Fridge": "Refrigerator Bucket",
    "Ice Bucket Freezer": "Freezer Bucket",
    "Ice Maker Bucket Status State Full Fridge": "Refrigerator Bucket Status",
    "Ice Maker Bucket Status State Full Freezer": "Freezer Bucket Status",
    # The name GE uses
    "Fridge Ice Boost": "Quick Ice",
    "Dispenser": "Hot Water",
    "Water Filter Status": "Filter",
    "Water Filter Status Percent Remaining": "Filter Remaining",
    "Water Filter Status Days Remaining": "Filter Days Remaining",
    # The name GE uses. It is off while hot water is only used remotely
    "Hot Water In Use": "Hot Water Local Use",
    "Hot Water Set Temp": "Hot Water Set Temperature",
    "Hot Water Status Current Temp": "Hot Water Temperature",
    "Hot Water Status Status": "Hot Water Status",
    "Hot Water Status Faulted": "Hot Water Fault",
    "Hot Water Status Time Until Ready": "Hot Water Ready In",
}

# These are only unique while the freezer is a device of its own
_COMPARTMENT_NATIVE_NAMES: dict[str, str | None] = {
    "Fridge": None,
    "Door Status Fridge Left": "Left Door",
    "Door Status Fridge Right": "Right Door",
    "Temperature Setting Fridge": "Temperature Setting",
    "Setpoint Limits Fridge Min": "Minimum Temperature",
    "Setpoint Limits Fridge Max": "Maximum Temperature",
    "Freezer": None,
    "Door Status Freezer": "Door",
    "Temperature Setting Freezer": "Temperature Setting",
    "Setpoint Limits Freezer Min": "Minimum Temperature",
    "Setpoint Limits Freezer Max": "Maximum Temperature",
}


class FridgeApi(ApplianceApi):
    """API class for fridge objects"""
    APPLIANCE_TYPE = ErdApplianceType.FRIDGE

    @property
    def _has_separate_freezer(self) -> bool:
        """Whether the appliance has a freezer next to a fresh food compartment.

        If not, the only compartment is the appliance itself. Models that do not
        report their configuration are treated as having both, as they are when
        the entities are created."""
        if self.appliance.appliance_type != ErdApplianceType.FRIDGE:
            return False
        model_info: FridgeModelInfo | None = self.try_get_erd_value(ErdCode.FRIDGE_MODEL_INFO)
        return model_info is None or (model_info.has_fridge and model_info.has_freezer)

    @property
    def _has_two_ice_makers(self) -> bool:
        """Whether there is an ice maker in both compartments."""
        control: IceMakerControlStatus | None = self.try_get_erd_value(ErdCode.ICE_MAKER_CONTROL)
        return control is not None and ErdOnOff.NA not in (control.status_fridge, control.status_freezer)

    @property
    def _has_two_ice_buckets(self) -> bool:
        """Whether there is an ice bucket in both compartments."""
        status: FridgeIceBucketStatus | None = self.try_get_erd_value(ErdCode.ICE_MAKER_BUCKET_STATUS)
        return status is not None and status.is_present_fridge and status.is_present_freezer

    @property
    def _has_hot_water(self) -> bool:
        """Whether there is a hot water dispenser."""
        status: HotWaterStatus | None = self.try_get_erd_value(ErdCode.HOT_WATER_STATUS)
        return status is not None and status.status != ErdHotWaterStatus.NA

    @property
    def _supports_k_cups(self) -> bool:
        """Whether a K-Cup brewer can be attached to the hot water dispenser."""
        status: HotWaterStatus | None = self.try_get_erd_value(ErdCode.HOT_WATER_STATUS)
        return status is not None and status.brew_module != ErdPresent.NA

    def _get_part_name(self, part: FridgePart) -> str:
        """Return the name of the child device of a part."""
        if part is FridgePart.ICE_MAKER and self._has_two_ice_makers:
            return "Ice Makers"
        return _PART_NAMES[part]

    def _get_part(self, entity: Entity) -> FridgePart | None:
        """Return the part an entity belongs to, or None for the appliance itself."""
        part: FridgePart | None = None
        if isinstance(entity, GeFreezer):
            part = FridgePart.FREEZER
        elif isinstance(entity, (GeDispenser, GeKCupSwitch)):
            part = FridgePart.WATER_DISPENSER
        elif isinstance(entity, GeErdEntity):
            part = _ERD_PARTS.get(entity.erd_code)
            if (
                isinstance(entity, (GeErdPropertySensor, GeErdPropertyBinarySensor))
                and entity.erd_code in _COMPARTMENT_ERDS
                and entity.erd_property in _FREEZER_PROPERTIES
            ):
                part = FridgePart.FREEZER

        if part is FridgePart.FREEZER and not self._has_separate_freezer:
            return None
        return part

    def native_entity_name(self, name: str) -> str | None:
        """Return the short name of an entity on the device of its part."""
        # An only ice maker is its device, and an only bucket needs no location
        if name == "Ice Maker Control":
            return "Refrigerator" if self._has_two_ice_makers else None
        if name == "Ice Maker Bucket Status":
            return "All Buckets" if self._has_two_ice_buckets else "Ice Bucket Status"
        if name in ("Ice Bucket Fridge", "Ice Bucket Freezer") and not self._has_two_ice_buckets:
            return "Ice Bucket"
        if name in _COMPARTMENT_NATIVE_NAMES and self._has_separate_freezer:
            return _COMPARTMENT_NATIVE_NAMES[name]
        return _NATIVE_NAMES.get(name, name)

    def entity_device_info(self, entity: Entity) -> DeviceInfo | ChildDeviceInfo:
        """Return the refrigerator, or the child device of the entity's part."""
        part = self._get_part(entity)
        if part is None or self.device_id is None:
            return self.device_info
        return ChildDeviceInfo(
            identifiers={(DOMAIN, f"{self.mac_addr}_{part.value}")},
            name=self._get_part_name(part),
            parent_device_id=self.device_id,
        )

    async def async_set_erd_value(self, erd_code: ErdCodeType, value: Any) -> None:
        """Send a new ERD value, unless it affects someone at the refrigerator.

        GE specifies that the hot water temperature must not be written while hot
        water is used at the refrigerator: it may be running into someone's cup."""
        if erd_code == ErdCode.HOT_WATER_SET_TEMP and self.try_get_erd_value(ErdCode.HOT_WATER_IN_USE):
            raise ServiceValidationError(
                "Hot water is being used at the refrigerator. Try again when that is finished."
            )
        await super().async_set_erd_value(erd_code, value)

    def get_superseded_entities(self) -> list[Entity]:
        """Create the entities that another control or binary sensor repeats."""
        control: IceMakerControlStatus | None = self.try_get_erd_value(ErdCode.ICE_MAKER_CONTROL)
        buckets: FridgeIceBucketStatus | None = self.try_get_erd_value(ErdCode.ICE_MAKER_BUCKET_STATUS)
        entities: list[Entity] = []
        for compartment in ("fridge", "freezer"):
            if control is not None and getattr(control, f"status_{compartment}") != ErdOnOff.NA:
                entities.append(GeErdPropertyBinarySensor(self, ErdCode.ICE_MAKER_CONTROL, f"status_{compartment}", entity_category=EntityCategory.DIAGNOSTIC))
            if buckets is not None and getattr(buckets, f"is_present_{compartment}"):
                entities.append(GeErdPropertySensor(self, ErdCode.ICE_MAKER_BUCKET_STATUS, f"state_full_{compartment}", entity_category=EntityCategory.DIAGNOSTIC))
        if buckets is not None and (buckets.is_present_fridge or buckets.is_present_freezer):
            entities.append(GeErdSensor(self, ErdCode.ICE_MAKER_BUCKET_STATUS, entity_category=EntityCategory.DIAGNOSTIC))
        if self._has_hot_water:
            # The water heater has all of these
            entities += [
                GeErdSensor(self, ErdCode.HOT_WATER_SET_TEMP),
                GeErdPropertySensor(self, ErdCode.HOT_WATER_STATUS, "status", icon_override="mdi:information-outline"),
                GeErdPropertySensor(self, ErdCode.HOT_WATER_STATUS, "current_temp", device_class_override=SensorDeviceClass.TEMPERATURE, data_type_override=ErdDataType.INT),
            ]
            # Without K-Cup support, it only starts and stops heating
            if not self._supports_k_cups:
                entities.append(GeKCupSwitch(self))
        return entities

    def get_all_entities(self) -> list[Entity]:
        base_entities = super().get_all_entities()

        fridge_entities: list[Entity] = []
        freezer_entities: list[Entity] = []
        dispenser_entities: list[Entity] = []

        # Get the statuses used to determine presence

        ice_maker_control: IceMakerControlStatus | None = self.try_get_erd_value(ErdCode.ICE_MAKER_CONTROL)
        ice_bucket_status: FridgeIceBucketStatus | None = self.try_get_erd_value(ErdCode.ICE_MAKER_BUCKET_STATUS)
        water_filter = self.try_get_erd_value(ErdCode.WATER_FILTER_STATUS)
        water_filter_status: ErdFilterStatus | None = getattr(water_filter, "status", water_filter)
        air_filter: ErdFilterStatus | None = self.try_get_erd_value(ErdCode.AIR_FILTER_STATUS)
        fridge_model_info: FridgeModelInfo | None = self.try_get_erd_value(ErdCode.FRIDGE_MODEL_INFO)
        convertable_drawer: ErdConvertableDrawerMode | None = self.try_get_erd_value(ErdCode.CONVERTABLE_DRAWER_MODE)

        interior_light: int | None = self.try_get_erd_value(ErdCode.INTERIOR_LIGHT)
        proximity_light: ErdOnOff | None = self.try_get_erd_value(ErdCode.PROXIMITY_LIGHT)
        display_mode: ErdOnOff | None = self.try_get_erd_value(ErdCode.DISPLAY_MODE)
        lockout_mode: ErdOnOff | None = self.try_get_erd_value(ErdCode.LOCKOUT_MODE)
        turbo_cool: ErdOnOff | None = self.try_get_erd_value(ErdCode.TURBO_COOL_STATUS)
        turbo_freeze: ErdOnOff | None = self.try_get_erd_value(ErdCode.TURBO_FREEZE_STATUS)
        ice_boost: ErdOnOff | None = self.try_get_erd_value(ErdCode.FRIDGE_ICE_BOOST)

        units = self.hass.config.units

        # Entities that repeat what another entity already shows are disabled by
        # default rather than removed: Home Assistant only applies the default to
        # entities it has not seen before, so existing installs keep theirs.

        door_status: FridgeDoorStatus | None = self.try_get_erd_value(ErdCode.DOOR_STATUS)

        def has_door(door: str) -> bool:
            return getattr(door_status, door, ErdDoorStatus.NA) != ErdDoorStatus.NA

        fresh_food_doors = sum(has_door(door) for door in GeFridgeDoorsBinarySensor.DOORS)
        door_count = fresh_food_doors + has_door("freezer")

        # Common entities
        common_entities: list[Entity] = [
            GeErdSensor(self, ErdCode.FRIDGE_MODEL_INFO, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.DOOR_STATUS, entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=door_count == 0),
            # With a single door, its own sensor says the same
            GeErdPropertyBinarySensor(self, ErdCode.DOOR_STATUS, "any_open", device_class_override=BinarySensorDeviceClass.DOOR, entity_registry_enabled_default=door_count != 1)
        ]

        # Without a freezer door, the sensor of all doors says the same
        if fresh_food_doors > 1 and has_door("freezer"):
            common_entities.append(GeFridgeDoorsBinarySensor(self))

        # Per-door binary sensors for legacy DOOR_STATUS. They have the open and closed
        # door icons of their device class, as no refrigerator icon shows an open door.
        if door_status is not None:
            for door_property in ("fridge_left", "fridge_right", "freezer", "drawer"):
                if not has_door(door_property):
                    continue
                common_entities.append(
                    GeErdPropertyBinarySensor(
                        self,
                        ErdCode.DOOR_STATUS,
                        door_property,
                        device_class_override=BinarySensorDeviceClass.DOOR,
                    )
                )

        # Fridge V2 per-door binary sensors
        for v2_door_erd in (
            ErdCode.FRIDGE_FRESH_FOOD_DOOR_1_STATUS,
            ErdCode.FRIDGE_FRESH_FOOD_DOOR_2_STATUS,
            ErdCode.FRIDGE_FRESH_FOOD_DOOR_3_STATUS,
            ErdCode.FRIDGE_FREEZER_DOOR_1_STATUS,
            ErdCode.FRIDGE_CONVERTIBLE_COMPARTMENT_DOOR_1_STATUS,
        ):
            if self.has_erd_code(v2_door_erd):
                common_entities.append(
                    GeErdBinarySensor(
                        self,
                        v2_door_erd,
                        device_class_override=BinarySensorDeviceClass.DOOR,
                    )
                )

        # Temperature Setpoint & Setpoint Limits sensors. The temperature control of
        # each zone has them as its target, minimum, and maximum temperature.
        setpoints: FridgeSetPoints | None = self.try_get_erd_value(ErdCode.TEMPERATURE_SETTING)
        setpoint_limits: FridgeSetPointLimits | None = self.try_get_erd_value(ErdCode.SETPOINT_LIMITS)
        if setpoints is not None:
            for zone, has_zone in (
                ("fridge", fridge_model_info is None or fridge_model_info.has_fridge),
                ("freezer", fridge_model_info is None or fridge_model_info.has_freezer),
            ):
                if not has_zone:
                    continue
                common_entities.append(
                    GeErdPropertySensor(
                        self,
                        ErdCode.TEMPERATURE_SETTING,
                        zone,
                        device_class_override=SensorDeviceClass.TEMPERATURE,
                        data_type_override=ErdDataType.INT,
                        entity_registry_enabled_default=False,
                    )
                )
                if setpoint_limits is not None:
                    for bound in ("min", "max"):
                        common_entities.append(
                            GeErdPropertySensor(
                                self,
                                ErdCode.SETPOINT_LIMITS,
                                f"{zone}_{bound}",
                                device_class_override=SensorDeviceClass.TEMPERATURE,
                                data_type_override=ErdDataType.INT,
                                entity_category=EntityCategory.DIAGNOSTIC,
                                entity_registry_enabled_default=False,
                            )
                        )

        # AutoFill Pitcher & Hydration Station entities
        if self.has_erd_code(ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE):
            common_entities.append(
                GeErdBinarySensor(self, ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE)
            )
            common_entities.append(
                GeErdSensor(self, ErdCode.FRIDGE_AUTOFILL_PITCHER_STATE, entity_category=EntityCategory.DIAGNOSTIC, entity_registry_enabled_default=False)
            )
        if self.has_erd_code(ErdCode.FRIDGE_AUTOFILL_PITCHER_PRESENT):
            common_entities.append(
                GeErdBinarySensor(
                    self,
                    ErdCode.FRIDGE_AUTOFILL_PITCHER_PRESENT,
                    device_class_override=BinarySensorDeviceClass.PRESENCE,
                    icon_on_override="mdi:cup-water",
                    icon_off_override="mdi:cup-off-outline",
                )
            )
        if self.has_erd_code(ErdCode.FRIDGE_AUTOFILL_PITCHER_FULL):
            common_entities.append(
                GeErdBinarySensor(
                    self,
                    ErdCode.FRIDGE_AUTOFILL_PITCHER_FULL,
                    icon_on_override="mdi:water-check",
                    icon_off_override="mdi:water-outline",
                )
            )
        if self.has_erd_code(ErdCode.FRIDGE_HYDRATION_STATION_TOTAL_CONSUMPTION):
            common_entities.append(
                GeErdSensor(
                    self,
                    ErdCode.FRIDGE_HYDRATION_STATION_TOTAL_CONSUMPTION,
                    device_class_override=SensorDeviceClass.VOLUME,
                    uom_override=UnitOfVolume.FLUID_OUNCES,
                    state_class_override=SensorStateClass.TOTAL_INCREASING,
                    icon_override="mdi:water-pump",
                )
            )

        # Alert Notifications property binary sensors
        alerts: FridgeAlertNotifications | None = self.try_get_erd_value(ErdCode.FRIDGE_ALERT_NOTIFICATIONS)
        if alerts is not None or self.has_erd_code(ErdCode.FRIDGE_ALERT_NOTIFICATIONS):
            for alert_prop in getattr(FridgeAlertNotifications, "_fields", ()) + ("any_alert",):
                common_entities.append(
                    GeErdPropertyBinarySensor(
                        self,
                        ErdCode.FRIDGE_ALERT_NOTIFICATIONS,
                        alert_prop,
                        device_class_override=BinarySensorDeviceClass.PROBLEM,
                        entity_category=EntityCategory.DIAGNOSTIC,
                    )
                )

        # Fridge entities
        if fridge_model_info is None or fridge_model_info.has_fridge:
            fridge_entities.extend([
                GeErdPropertySensor(self, ErdCode.CURRENT_TEMPERATURE, "fridge"),
                GeFridge(self),
            ])
            if turbo_cool is not None:
                fridge_entities.append(GeErdSwitch(self, ErdCode.TURBO_COOL_STATUS, icon_on_override="mdi:snowflake", icon_off_override="mdi:snowflake-off", entity_category=EntityCategory.CONFIG))
            if(ice_maker_control and ice_maker_control.status_fridge != ErdOnOff.NA):
                fridge_entities.append(GeFridgeIceControlSwitch(self, "fridge"))
            if(water_filter_status and water_filter_status != ErdFilterStatus.NA):
                fridge_entities.append(GeFridgeWaterFilterStatusSensor(self, ErdCode.WATER_FILTER_STATUS))
                if water_filter is not None:
                    if getattr(water_filter, "percent_remaining", None) is not None:
                        fridge_entities.append(
                            GeFridgeWaterFilterPropertySensor(
                                self,
                                ErdCode.WATER_FILTER_STATUS,
                                "percent_remaining",
                                uom_override=PERCENTAGE,
                                state_class_override=SensorStateClass.MEASUREMENT,
                                icon_override="mdi:water-percent",
                            )
                        )
                    if getattr(water_filter, "days_remaining", None) is not None:
                        fridge_entities.append(
                            GeFridgeWaterFilterPropertySensor(
                                self,
                                ErdCode.WATER_FILTER_STATUS,
                                "days_remaining",
                                device_class_override=SensorDeviceClass.DURATION,
                                uom_override=UnitOfTime.DAYS,
                                state_class_override=SensorStateClass.MEASUREMENT,
                                icon_override="mdi:calendar-clock",
                            )
                        )
            if(air_filter and air_filter != ErdFilterStatus.NA):
                fridge_entities.append(GeErdSensor(self, ErdCode.AIR_FILTER_STATUS))
            if(ice_bucket_status and ice_bucket_status.is_present_fridge):
                fridge_entities.append(GeFridgeIceBucketBinarySensor(self, "fridge"))
            if(interior_light is not None and interior_light != 255):
                fridge_entities.append(GeErdLight(self, ErdCode.INTERIOR_LIGHT, entity_category=EntityCategory.CONFIG))
            if(proximity_light and proximity_light != ErdOnOff.NA):
                fridge_entities.append(GeErdSwitch(self, ErdCode.PROXIMITY_LIGHT, ErdOnOffBoolConverter(), icon_on_override="mdi:lightbulb-on", icon_off_override="mdi:lightbulb", entity_category=EntityCategory.CONFIG))
            if(convertable_drawer and convertable_drawer != ErdConvertableDrawerMode.NA):
                fridge_entities.append(GeErdSelect(self, ErdCode.CONVERTABLE_DRAWER_MODE, ConvertableDrawerModeOptionsConverter(units), entity_category=EntityCategory.CONFIG))
            if(display_mode and display_mode != ErdOnOff.NA):
                fridge_entities.append(GeErdSwitch(self, ErdCode.DISPLAY_MODE, ErdOnOffBoolConverter(), icon_on_override="mdi:lightbulb-on", icon_off_override="mdi:lightbulb", entity_category=EntityCategory.CONFIG))
            if(lockout_mode and lockout_mode != ErdOnOff.NA):
                fridge_entities.append(GeErdSwitch(self, ErdCode.LOCKOUT_MODE, ErdOnOffBoolConverter(), icon_on_override="mdi:lock", icon_off_override="mdi:lock-open", entity_category=EntityCategory.CONFIG))

        # Freezer entities
        if fridge_model_info is None or fridge_model_info.has_freezer:
            freezer_entities.extend([
                GeErdPropertySensor(self, ErdCode.CURRENT_TEMPERATURE, "freezer"),
                GeFreezer(self),
            ])
            if turbo_freeze is not None:
                freezer_entities.append(GeErdSwitch(self, ErdCode.TURBO_FREEZE_STATUS, icon_on_override="mdi:snowflake", icon_off_override="mdi:snowflake-off", entity_category=EntityCategory.CONFIG))
            if ice_boost is not None:
                freezer_entities.append(GeErdSwitch(self, ErdCode.FRIDGE_ICE_BOOST, icon_on_override="mdi:snowflake", icon_off_override="mdi:snowflake-off", entity_category=EntityCategory.CONFIG))
            if(ice_maker_control and ice_maker_control.status_freezer != ErdOnOff.NA):
                # Next to a fridge ice maker, which has the unsuffixed unique ID, this one
                # needs an ID of its own
                if any(isinstance(entity, GeFridgeIceControlSwitch) for entity in fridge_entities):
                    freezer_entities.append(GeFridgeIceControlSwitch(self, "freezer", id_suffix="freezer", name_override="ice_maker_control_freezer"))
                    freezer_entities.append(GeFridgeAllIceControlSwitch(self))
                else:
                    freezer_entities.append(GeFridgeIceControlSwitch(self, "freezer"))
            if(ice_bucket_status and ice_bucket_status.is_present_freezer):
                freezer_entities.append(GeFridgeIceBucketBinarySensor(self, "freezer"))

        # Dispenser entities
        if self._has_hot_water:
            # The dispenser has the set and current temperature as its own
            dispenser_entities.extend([
                GeErdBinarySensor(self, ErdCode.HOT_WATER_IN_USE, device_class_override=BinarySensorDeviceClass.RUNNING),
                GeErdPropertySensor(
                    self,
                    ErdCode.HOT_WATER_STATUS,
                    "time_until_ready",
                    icon_override="mdi:timer-outline",
                    device_class_override=SensorDeviceClass.DURATION,
                    uom_override=UnitOfTime.SECONDS,
                    data_type_override=ErdDataType.TIMESPAN,
                ),
                GeErdPropertyBinarySensor(self, ErdCode.HOT_WATER_STATUS, "faulted", device_class_override=BinarySensorDeviceClass.PROBLEM, entity_category=EntityCategory.DIAGNOSTIC),
                GeDispenser(self),
            ])
            if self._supports_k_cups:
                dispenser_entities.append(GeKCupSwitch(self))

        entities = base_entities + common_entities + fridge_entities + freezer_entities + dispenser_entities
        return entities