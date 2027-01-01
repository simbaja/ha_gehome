"""Model and capability-based appliance type quirks."""

from collections.abc import Callable, Collection
from typing import NamedTuple

from gehomesdk.erd import ErdApplianceType, ErdCode, ErdCodeType

from .base import ApplianceApi
from .dishwasher import DishwasherApi
from .wine_chiller import WineChillerApi

_UPPER_DRAWER_ERDS = frozenset(
    {
        ErdCode.DISHWASHER_UPPER_CYCLE_STATE,
        ErdCode.DISHWASHER_UPPER_USER_SETTING,
        ErdCode.DISHWASHER_UPPER_TIME_REMAINING,
        ErdCode.DISHWASHER_UPPER_DOOR_STATUS,
    }
)


class ApplianceQuirk(NamedTuple):
    """Declarative override mapping an appliance to a specific ApplianceApi."""

    matches: Callable[[ErdApplianceType, str | None, Collection[ErdCodeType]], bool]
    api_type: type[ApplianceApi]


def _is_single_dishdrawer(
    appliance_type: ErdApplianceType,
    model_number: str | None,
    known_properties: Collection[ErdCodeType],
) -> bool:
    """Detect single DishDrawers that misreport DUAL_DISH_WASHER ('20', #497)."""
    if appliance_type != ErdApplianceType.DUAL_DISH_WASHER:
        return False
    if isinstance(model_number, str) and model_number.upper().startswith("DDS"):
        return True
    has_lower = (
        ErdCode.DISHWASHER_CYCLE_STATE in known_properties
        or ErdCode.DISHWASHER_USER_SETTING in known_properties
    )
    has_upper = any(erd in known_properties for erd in _UPPER_DRAWER_ERDS)
    return has_lower and not has_upper


def _is_dual_zone_wine_chiller(
    appliance_type: ErdApplianceType,
    model_number: str | None,
    _known_properties: Collection[ErdCodeType],
) -> bool:
    """Only these models map fridge/freezer to upper/lower zones behind one door."""
    return (
        appliance_type == ErdApplianceType.WINE_CHILLER
        and isinstance(model_number, str)
        and model_number.strip().upper() in {"CCR06DM2PBS5", "CCP06DP4PBW2"}
    )


APPLIANCE_QUIRKS: tuple[ApplianceQuirk, ...] = (
    ApplianceQuirk(_is_single_dishdrawer, DishwasherApi),
    ApplianceQuirk(_is_dual_zone_wine_chiller, WineChillerApi),
)


def resolve_appliance_quirk(
    appliance_type: ErdApplianceType,
    model_number: str | None = None,
    known_properties: Collection[ErdCodeType] = (),
) -> type[ApplianceApi] | None:
    """Return an overridden ApplianceApi class if any quirk matches, else None."""
    for quirk in APPLIANCE_QUIRKS:
        if quirk.matches(appliance_type, model_number, known_properties):
            return quirk.api_type
    return None
