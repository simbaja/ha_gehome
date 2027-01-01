import logging
from typing import Any

from gehomesdk import ErdCode, ErdOnOff, IceMakerControlStatus
from homeassistant.const import EntityCategory
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from ..common import BoolConverter, GeErdSwitch

_LOGGER = logging.getLogger(__name__)

class GeFridgeIceControlSwitch(GeErdSwitch):    
    def __init__(self, api: ApplianceApiProtocol, control_type: str, id_suffix: str | None = None, name_override: str | None = None):
        """Initialize the switch of one ice maker.

        Args:
            api: The appliance the ice maker belongs to.
            control_type: The compartment of the ice maker, "fridge" or "freezer".
            id_suffix: Tells the switches of an appliance with several apart. An
                only ice maker has none, whichever compartment it is in, so that
                existing entities keep their unique ID.
            name_override: The name, in the form of an ERD code.
        """
        super().__init__(api, ErdCode.ICE_MAKER_CONTROL, BoolConverter(), erd_override=name_override, entity_category=EntityCategory.CONFIG)
        self._control_type = control_type
        self._id_suffix = id_suffix

    @cached_property
    def unique_id(self) -> str | None:
        unique_id = super().unique_id
        return f"{unique_id}_{self._id_suffix}" if self._id_suffix else unique_id
    
    @property
    def control_status(self) -> IceMakerControlStatus:
        return self.appliance.get_erd_value(ErdCode.ICE_MAKER_CONTROL)

    @property
    def is_on(self) -> bool:
        if self._control_type == "fridge":
            return self.control_status.status_fridge == ErdOnOff.ON
        else:
            return self.control_status.status_freezer == ErdOnOff.ON
 
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the switch on."""
        _LOGGER.debug(f"Turning on {self.unique_id}")

        old_status = self.control_status
        if self._control_type == "fridge":
            new_status = IceMakerControlStatus(ErdOnOff.ON, old_status.status_freezer)
        else:
            new_status = IceMakerControlStatus(old_status.status_fridge, ErdOnOff.ON)

        await self._async_set_erd_value(self.erd_code, new_status)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the switch off."""
        _LOGGER.debug(f"Turning off {self.unique_id}")

        old_status = self.control_status
        if self._control_type == "fridge":
            new_status = IceMakerControlStatus(ErdOnOff.OFF, old_status.status_freezer)
        else:
            new_status = IceMakerControlStatus(old_status.status_fridge, ErdOnOff.OFF)

        await self._async_set_erd_value(self.erd_code, new_status)


class GeFridgeAllIceControlSwitch(GeFridgeIceControlSwitch):
    """Switch for both ice makers of a refrigerator.

    The appliance has no such control, but it reports and sets both ice makers in
    one value, so this takes a single command. Like a switch group, it is on when
    either of them is.
    """

    def __init__(self, api: ApplianceApiProtocol) -> None:
        super().__init__(api, "all", id_suffix="all", name_override="ice_makers")

    @property
    def is_on(self) -> bool:
        return ErdOnOff.ON in self.control_status

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn both ice makers on."""
        await self._async_set_erd_value(self.erd_code, IceMakerControlStatus(ErdOnOff.ON, ErdOnOff.ON))

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn both ice makers off."""
        await self._async_set_erd_value(self.erd_code, IceMakerControlStatus(ErdOnOff.OFF, ErdOnOff.OFF))
