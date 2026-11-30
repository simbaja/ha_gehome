from gehomesdk import ErdCodeType
from gehomesdk.erd.values.dishwasher import ErdErrorState
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.const import EntityCategory

from ...protocols import ApplianceApiProtocol
from ..common import GeErdBinarySensor


class GeDishwasherErrorActiveBinarySensor(GeErdBinarySensor):
    """Binary sensor indicating whether a dishwasher error is active."""

    def __init__(
        self,
        api: ApplianceApiProtocol,
        erd_code: ErdCodeType,
        erd_override: str,
        entity_category: EntityCategory = EntityCategory.DIAGNOSTIC,
    ):
        super().__init__(
            api,
            erd_code=erd_code,
            erd_override=erd_override,
            device_class_override=BinarySensorDeviceClass.PROBLEM,
            entity_category=entity_category,
        )

    @property
    def is_on(self) -> bool | None:  # type: ignore
        state: ErdErrorState | None = self.api.try_get_erd_value(self.erd_code)
        if state is None:
            return None
        # Fisher & Paykel DishDrawers report active faults with byte 1 == 0x00
        # (e.g. "0500") and clear to "0000" when resolved.
        if self.api.is_fisher_paykel:
            return state.active or state.id != 0
        return state.active
