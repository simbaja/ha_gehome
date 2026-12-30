"""Home Assistant entities for confirmed single-door, dual-zone wine chillers."""

from typing import Literal

from gehomesdk import (
    ErdApplianceType,
    ErdCode,
    ErdCodeType,
    FridgeModelInfo,
    FridgeSetPointLimits,
    FridgeSetPoints,
)
from homeassistant.helpers.entity import Entity

from ..entities.fridge import (
    GeWineChillerDoorBinarySensor,
    GeWineChillerDoorStatusSensor,
    GeWineChillerZone,
    GeWineChillerZoneSensor,
)
from .fridge import FridgeApi


class WineChillerApi(FridgeApi):
    """Reuse refrigerator capabilities with the verified Café compartment layout."""

    APPLIANCE_TYPE = ErdApplianceType.WINE_CHILLER
    _model_info_name = "Model Info"

    def try_get_erd_value(self, code: ErdCodeType) -> object:
        """Treat undecoded model bytes as missing before FridgeApi reads zone flags."""
        value = super().try_get_erd_value(code)
        if code == ErdCode.FRIDGE_MODEL_INFO and not isinstance(value, FridgeModelInfo):
            return None
        return value

    def _get_door_entities(self) -> list[Entity]:
        """Use the aggregate door despite the two doors reported by model info."""
        return [GeWineChillerDoorStatusSensor(self), GeWineChillerDoorBinarySensor(self)]

    def _get_temperature_entities(
        self,
        fridge_model_info: FridgeModelInfo | None,
        setpoints: FridgeSetPoints | None,
        setpoint_limits: FridgeSetPointLimits | None,
    ) -> list[Entity]:
        """Expose independently reported settings and limits for supported zones."""
        entities: list[Entity] = []
        zones: tuple[Literal["fridge", "freezer"], ...] = ("fridge", "freezer")
        for zone in zones:
            if fridge_model_info is not None:
                supported = (
                    fridge_model_info.has_fridge if zone == "fridge" else fridge_model_info.has_freezer
                )
                if not supported:
                    continue
            if isinstance(setpoints, FridgeSetPoints):
                entities.append(GeWineChillerZoneSensor(self, zone, "setpoint"))
            if isinstance(setpoint_limits, FridgeSetPointLimits):
                entities.extend(
                    [
                        GeWineChillerZoneSensor(self, zone, "min"),
                        GeWineChillerZoneSensor(self, zone, "max"),
                    ]
                )
        return entities

    def _create_zone_control(self, zone: Literal["fridge", "freezer"]) -> GeWineChillerZone:
        """Keep the original zone key for registry identity and paired writes."""
        return GeWineChillerZone(self, zone)
