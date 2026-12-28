"""Factory mapping SmartHQ appliance types and quirks to ApplianceApi classes."""

from collections.abc import Collection
import logging

from gehomesdk.erd import ErdApplianceType, ErdCodeType

from .advantium import AdvantiumApi
from .base import ApplianceApi
from .biac import BiacApi
from .coffee_maker import CcmApi
from .cooktop import CooktopApi
from .dehumidifier import DehumidifierApi
from .dishwasher import DishwasherApi
from .dryer import DryerApi
from .dual_dishwasher import DualDishwasherApi
from .espresso_maker import EspressoMakerApi
from .fridge import FridgeApi
from .hood import HoodApi
from .microwave import MicrowaveApi
from .oim import OimApi
from .oven import OvenApi
from .pac import PacApi
from .quirks import resolve_appliance_quirk
from .sac import SacApi
from .toaster_oven import ToasterOvenApi
from .ucim import UcimApi
from .wac import WacApi
from .washer import WasherApi
from .washer_dryer import WasherDryerApi
from .water_filter import WaterFilterApi
from .water_heater import WaterHeaterApi
from .water_softener import WaterSoftenerApi

_LOGGER = logging.getLogger(__name__)

KNOWN_APPLIANCE_TYPES: dict[ErdApplianceType, type[ApplianceApi]] = {
    ErdApplianceType.OVEN: OvenApi,
    ErdApplianceType.COOKTOP: CooktopApi,
    ErdApplianceType.GAS_COOKTOP: CooktopApi,
    ErdApplianceType.ELECTRIC_COOKTOP: CooktopApi,
    ErdApplianceType.FRIDGE: FridgeApi,
    ErdApplianceType.BEVERAGE_CENTER: FridgeApi,
    # Wine chillers publish the same fridge ERD set (temperature setting/limits,
    # door status, interior light, display/lockout); verified on Cafe CCP06DP4PBW2 (#585).
    ErdApplianceType.WINE_CHILLER: FridgeApi,
    ErdApplianceType.DISH_WASHER: DishwasherApi,
    ErdApplianceType.DUAL_DISH_WASHER: DualDishwasherApi,
    ErdApplianceType.WASHER: WasherApi,
    ErdApplianceType.DRYER: DryerApi,
    ErdApplianceType.COMBINATION_WASHER_DRYER: WasherDryerApi,
    ErdApplianceType.POE_WATER_FILTER: WaterFilterApi,
    ErdApplianceType.WATER_SOFTENER: WaterSoftenerApi,
    ErdApplianceType.WATER_HEATER: WaterHeaterApi,
    ErdApplianceType.ADVANTIUM: AdvantiumApi,
    ErdApplianceType.TOASTER_OVEN: ToasterOvenApi,
    ErdApplianceType.AIR_CONDITIONER: WacApi,
    ErdApplianceType.SPLIT_AIR_CONDITIONER: SacApi,
    ErdApplianceType.PORTABLE_AIR_CONDITIONER: PacApi,
    ErdApplianceType.BUILT_IN_AIR_CONDITIONER: BiacApi,
    ErdApplianceType.HOOD: HoodApi,
    ErdApplianceType.MICROWAVE: MicrowaveApi,
    ErdApplianceType.OPAL_ICE_MAKER: OimApi,
    ErdApplianceType.UNDER_COUNTER_ICE_MAKER: UcimApi,
    ErdApplianceType.CAFE_COFFEE_MAKER: CcmApi,
    ErdApplianceType.ESPRESSO_MAKER: EspressoMakerApi,
    ErdApplianceType.DEHUMIDIFIER: DehumidifierApi,
}


def get_appliance_api_type(
    appliance_type: ErdApplianceType,
    model_number: str | None = None,
    known_properties: Collection[ErdCodeType] = (),
) -> type[ApplianceApi]:
    """Get the appropriate appliance API class, applying model/capability quirks."""
    _LOGGER.debug(f"Found device type: {appliance_type}")

    quirk_api_type = resolve_appliance_quirk(
        appliance_type,
        model_number=model_number,
        known_properties=known_properties,
    )
    if quirk_api_type is not None:
        _LOGGER.debug(
            "Applying appliance quirk %s for type=%s model=%s",
            quirk_api_type.__name__,
            appliance_type,
            model_number,
        )
        return quirk_api_type

    return KNOWN_APPLIANCE_TYPES.get(appliance_type, ApplianceApi)
