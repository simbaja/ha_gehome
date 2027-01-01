"""Combined door sensor of the fresh food compartment."""

from gehomesdk import ErdCode, ErdDoorStatus, FridgeDoorStatus
from homeassistant.components.binary_sensor import BinarySensorDeviceClass

from ...protocols import ApplianceApiProtocol
from ..common import GeErdPropertyBinarySensor


class GeFridgeDoorsBinarySensor(GeErdPropertyBinarySensor):
    """Whether any fresh food door or drawer is open.

    Unlike the ``any_open`` property of the door status, this leaves out the
    freezer, which is a device of its own with its own door sensor.
    """

    DOORS = ("fridge_left", "fridge_right", "drawer")

    def __init__(self, api: ApplianceApiProtocol) -> None:
        super().__init__(
            api,
            ErdCode.DOOR_STATUS,
            "fridge",
            device_class_override=BinarySensorDeviceClass.DOOR,
        )

    @property
    def is_on(self) -> bool | None:
        """Return True if any of the doors is open."""
        status: FridgeDoorStatus | None = self.api.try_get_erd_value(self.erd_code)
        if status is None:
            return None
        return any(getattr(status, door) == ErdDoorStatus.OPEN for door in self.DOORS)
