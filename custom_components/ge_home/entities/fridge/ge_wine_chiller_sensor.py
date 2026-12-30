"""Read-only temperature settings and single-door state for Café wine chillers."""

from typing import Literal

from gehomesdk import (
    ErdCode,
    ErdDataType,
    ErdDoorStatus,
    FridgeDoorStatus,
    FridgeSetPointLimits,
    FridgeSetPoints,
)
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import EntityCategory
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from ..common import GeErdPropertyBinarySensor, GeErdPropertySensor, GeErdSensor


class GeWineChillerZoneSensor(GeErdPropertySensor):
    """Expose a zone's configured target or appliance-reported constraint."""

    def __init__(
        self,
        api: ApplianceApiProtocol,
        zone: Literal["fridge", "freezer"],
        kind: Literal["setpoint", "min", "max"],
    ) -> None:
        """Derive the ERD and property together to preserve existing registry IDs."""
        if zone not in ("fridge", "freezer") or kind not in ("setpoint", "min", "max"):
            raise ValueError("Unsupported wine chiller zone or temperature setting")
        label, icon = {
            "setpoint": ("Setpoint", "mdi:thermometer"),
            "min": ("Minimum", "mdi:thermometer-low"),
            "max": ("Maximum", "mdi:thermometer-high"),
        }[kind]
        self._label = f"{'Upper' if zone == 'fridge' else 'Lower'} Zone {label}"
        target = kind == "setpoint"
        super().__init__(
            api,
            ErdCode.TEMPERATURE_SETTING if target else ErdCode.SETPOINT_LIMITS,
            zone if target else f"{zone}_{kind}",
            icon_override=icon,
            device_class_override=SensorDeviceClass.TEMPERATURE,
            data_type_override=ErdDataType.INT,
            entity_category=None if target else EntityCategory.DIAGNOSTIC,
        )

    @cached_property
    def name(self) -> str:
        """Use physical zone labels without appending the internal property name."""
        return self._format_name(self._label)

    @cached_property
    def state_class(self) -> None:
        """Exclude configured temperatures from measurement statistics."""
        return None

    @property
    def native_value(self) -> int | None:
        """Read complete SDK values in Fahrenheit without synthesizing missing limits."""
        value = self.api.try_get_erd_value(self.erd_code)
        if self.erd_code == ErdCode.TEMPERATURE_SETTING:
            if not isinstance(value, FridgeSetPoints):
                return None
        elif not isinstance(value, FridgeSetPointLimits):
            return None

        # Reject the whole compound reading if any field is invalid, as for zone writes.
        if not all(type(field) is int and -128 <= field <= 127 for field in value):
            return None
        if isinstance(value, FridgeSetPointLimits) and (
            value.fridge_min >= value.fridge_max or value.freezer_min >= value.freezer_max
        ):
            return None
        return getattr(value, self.erd_property)


def _door_open(api: ApplianceApiProtocol) -> bool | None:
    """Validate the SDK aggregate without inferring a physical door count."""
    value = api.try_get_erd_value(ErdCode.DOOR_STATUS)
    if not isinstance(value, FridgeDoorStatus):
        return None
    fields = (value.fridge_right, value.fridge_left, value.freezer, value.drawer)
    if not all(type(field) is ErdDoorStatus for field in fields):
        return None

    # any_open only tests a text suffix. Even all-NA fields can decode as Closed.
    if value.status == "Closed" and all(field == ErdDoorStatus.CLOSED for field in fields):
        return value.any_open
    if value.status in ("Fridge Open", "Freezer Open", "Drawer Open", "Multiple Open", "Open"):
        if ErdDoorStatus.OPEN in fields:
            return value.any_open
    return None


class GeWineChillerDoorBinarySensor(GeErdPropertyBinarySensor):
    """Represent the confirmed single door using the aggregate property."""

    def __init__(self, api: ApplianceApiProtocol) -> None:
        """Retain the aggregate binary sensor identity."""
        super().__init__(
            api, ErdCode.DOOR_STATUS, "any_open", device_class_override=BinarySensorDeviceClass.DOOR
        )

    @cached_property
    def name(self) -> str:
        """Return the single physical door name."""
        return self._format_name("Door")

    @property
    def is_on(self) -> bool | None:
        """Return the validated aggregate door state."""
        return _door_open(self.api)

    def _get_icon(self) -> str:
        """Avoid showing a closed door when its state is unknown."""
        opened = self.is_on
        if opened is None:
            return "mdi:door"
        return "mdi:door-open" if opened else "mdi:door-closed"


class GeWineChillerDoorStatusSensor(GeErdSensor):
    """Expose a diagnostic status without refrigerator compartment labels."""

    def __init__(self, api: ApplianceApiProtocol) -> None:
        """Retain the existing door status sensor identity."""
        super().__init__(
            api, ErdCode.DOOR_STATUS, icon_override="mdi:door", entity_category=EntityCategory.DIAGNOSTIC
        )

    @property
    def native_value(self) -> str | None:
        """Describe the same state as the door binary sensor."""
        opened = _door_open(self.api)
        if opened is None:
            return None
        return "Open" if opened else "Closed"

    @property
    def extra_state_attributes(self) -> None:
        """Suppress the SDK's individual refrigerator door fields."""
        return None
