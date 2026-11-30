import logging

from gehomesdk.erd import ErdApplianceType

from .base import ApplianceApi as ApplianceApi
from .oven import OvenApi as OvenApi
from .toaster_oven import ToasterOvenApi as ToasterOvenApi
from .cooktop import CooktopApi as CooktopApi
from .fridge import FridgeApi as FridgeApi
from .dishwasher import DishwasherApi as DishwasherApi
from .washer import WasherApi as WasherApi
from .dryer import DryerApi as DryerApi
from .washer_dryer import WasherDryerApi as WasherDryerApi
from .water_filter import WaterFilterApi as WaterFilterApi
from .advantium import AdvantiumApi as AdvantiumApi
from .wac import WacApi as WacApi
from .sac import SacApi as SacApi
from .pac import PacApi as PacApi
from .biac import BiacApi as BiacApi
from .hood import HoodApi as HoodApi
from .microwave import MicrowaveApi as MicrowaveApi
from .water_softener import WaterSoftenerApi as WaterSoftenerApi
from .water_heater import WaterHeaterApi as WaterHeaterApi
from .oim import OimApi as OimApi
from .ucim import UcimApi as UcimApi
from .coffee_maker import CcmApi as CcmApi
from .dual_dishwasher import DualDishwasherApi as DualDishwasherApi
from .espresso_maker import EspressoMakerApi as EspressoMakerApi
from .dehumidifier import DehumidifierApi as DehumidifierApi

_LOGGER = logging.getLogger(__name__)


def get_appliance_api_type(appliance_type: ErdApplianceType) -> type[ApplianceApi]:
    """Get the appropriate appliance type"""
    _LOGGER.debug(f"Found device type: {appliance_type}")
    known_types: dict[ErdApplianceType, type[ApplianceApi]] = {
        ErdApplianceType.OVEN: OvenApi,
        ErdApplianceType.COOKTOP: CooktopApi,
        ErdApplianceType.GAS_COOKTOP: CooktopApi,
        ErdApplianceType.ELECTRIC_COOKTOP: CooktopApi,
        ErdApplianceType.FRIDGE: FridgeApi,
        ErdApplianceType.BEVERAGE_CENTER: FridgeApi,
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
        ErdApplianceType.DEHUMIDIFIER: DehumidifierApi
    }

    # Get the appliance type
    return known_types.get(appliance_type, ApplianceApi)
