"""Temperature controls for the two compartments of a Café wine chiller."""

from math import floor
from typing import TYPE_CHECKING, Literal

from gehomesdk import ErdCode, FridgeSetPointLimits, FridgeSetPoints
from homeassistant.components.water_heater import WaterHeaterEntityFeature
from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.exceptions import ServiceValidationError
from propcache.api import cached_property

from .const import OP_MODE_NORMAL, OP_MODE_SABBATH
from .ge_abstract_fridge import GeAbstractFridge

if TYPE_CHECKING:
    from ...devices.wine_chiller import WineChillerApi

# Verified CCR06DM2PBS5 bounds when the appliance omits its limits.
_DEFAULT_LIMITS = FridgeSetPointLimits(41, 61, 41, 61)


def _valid_range(low: object, high: object) -> bool:
    """Require ordered whole degrees representable by the SDK's signed byte."""
    return type(low) is int and type(high) is int and -128 <= low < high <= 127


class GeWineChillerZone(GeAbstractFridge):
    """Control one zone while retaining the refrigerator SDK keys and registry IDs."""

    def __init__(self, api: WineChillerApi, zone: Literal["fridge", "freezer"]) -> None:
        """Select the upper (fridge) or lower (freezer) compartment."""
        if zone not in ("fridge", "freezer"):
            raise ValueError(f"Unsupported wine chiller zone: {zone}")
        super().__init__(api)
        self._zone = zone
        self._adjust_zones = api.async_adjust_zones

    @property
    def heater_type(self) -> str:
        """Return the SDK field used for temperatures and the unique ID."""
        return self._zone

    @cached_property
    def name(self) -> str:
        """Return the physical zone name in the configured naming mode."""
        return self._format_name("Upper Zone" if self._zone == "fridge" else "Lower Zone")

    @property
    def icon(self) -> str:
        """Return the wine chiller icon."""
        return "mdi:glass-wine"

    def _limits(self) -> FridgeSetPointLimits | None:
        """Distinguish omitted limits from unsafe data for either shared setpoint."""
        limits = self.api.try_get_erd_value(ErdCode.SETPOINT_LIMITS)
        if limits is None:
            return _DEFAULT_LIMITS
        if (
            isinstance(limits, FridgeSetPointLimits)
            and _valid_range(limits.fridge_min, limits.fridge_max)
            and _valid_range(limits.freezer_min, limits.freezer_max)
        ):
            return limits
        return None

    @property
    def available(self) -> bool:
        """Disable control when the appliance supplies contradictory bounds."""
        return super().available and self._limits() is not None

    @property
    def min_temp(self) -> int:
        """Return a numeric HA display bound even while unavailable."""
        limits = self._limits() or _DEFAULT_LIMITS
        return limits.fridge_min if self._zone == "fridge" else limits.freezer_min

    @property
    def max_temp(self) -> int:
        """Return the upper display bound in native Fahrenheit."""
        limits = self._limits() or _DEFAULT_LIMITS
        return limits.fridge_max if self._zone == "fridge" else limits.freezer_max

    @property
    def target_temps(self) -> FridgeSetPoints | None:
        """Expose only complete SDK pairs to both state reads and writes."""
        targets = super().target_temps
        if (
            not isinstance(targets, FridgeSetPoints)
            or type(targets.fridge) is not int
            or type(targets.freezer) is not int
        ):
            return None
        return targets

    async def async_set_temperature(self, **kwargs: object) -> None:
        """Build the compound setting only once the preceding adjustment has settled."""
        await self._adjust_zones(lambda: self._updated_targets(kwargs.get(ATTR_TEMPERATURE)))

    def _updated_targets(self, value: object) -> FridgeSetPoints:
        """Validate native Fahrenheit before rounding to nearest degree, ties upward.

        HA may supply fractional Fahrenheit after converting Celsius. The SDK
        truncates fractions, which would bias those requests toward colder settings.
        """
        limits = self._limits()
        if limits is None:
            raise ServiceValidationError("Invalid wine chiller setpoint limits")
        upper = self._zone == "fridge"
        low = limits.fridge_min if upper else limits.freezer_min
        high = limits.fridge_max if upper else limits.freezer_max
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            raise ServiceValidationError("Expected a temperature within the zone limits")

        targets = self.target_temps
        if (
            targets is None
            or not limits.fridge_min <= targets.fridge <= limits.fridge_max
            or not limits.freezer_min <= targets.freezer <= limits.freezer_max
        ):
            raise ServiceValidationError("Missing or invalid wine chiller setpoints")

        target = floor(value + 0.5)
        return targets._replace(fridge=target) if upper else targets._replace(freezer=target)

    @property
    def supported_features(self) -> WaterHeaterEntityFeature:
        """Expose only the independently writable zone temperature."""
        return WaterHeaterEntityFeature.TARGET_TEMPERATURE

    @cached_property
    def operation_list(self) -> list[str]:
        """Return no selectable zone modes."""
        return []

    @property
    def current_operation(self) -> str:
        """Reflect the appliance-wide Sabbath switch when present."""
        if self.api.try_get_erd_value(ErdCode.SABBATH_MODE) is True:
            return OP_MODE_SABBATH
        return OP_MODE_NORMAL

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        """Prevent direct calls from reaching inherited turbo commands."""
        raise ServiceValidationError("Wine chiller zones have no selectable modes")

    async def async_set_sabbath_mode(self, sabbath_on: bool = True) -> None:
        """Reserve Sabbath adjustment for the appliance-wide switch."""
        raise ServiceValidationError("Use the appliance Sabbath mode switch")

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Omit refrigerator accessories and individual door states."""
        return {}
