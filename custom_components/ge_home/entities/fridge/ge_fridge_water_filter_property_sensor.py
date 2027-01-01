"""Fridge water filter status and remaining-life sensor entities."""

from gehomesdk import ErdFilterStatus, FridgeWaterFilterStatus

from ..common import GeErdPropertySensor, GeErdSensor

_SENTINEL_PERCENT = 255
_SENTINEL_DAYS = 65535


class GeFridgeWaterFilterStatusSensor(GeErdSensor):
    """Water filter status sensor reporting the appliance's own status code.

    Some fridges send 0xFF/0xFFFF sentinel values for remaining life even while
    reporting ``ErdFilterStatus.GOOD`` (issue #590), so the status must not be
    inferred from those placeholders.
    """

    def _get_icon(self) -> str | None:
        water_filter = self.api.try_get_erd_value(self.erd_code)
        status = getattr(water_filter, "status", water_filter)
        return "mdi:water-check" if status == ErdFilterStatus.GOOD else "mdi:water-alert"


class GeFridgeWaterFilterPropertySensor(GeErdPropertySensor):
    """Water filter remaining-life sensor handling 0xFF/0xFFFF sentinels.

    Appliances report 255% / 65535 days when remaining life is unavailable:
    - When the filter is ``EXPIRED``, return ``0`` (preserves issue #555).
    - Otherwise (e.g. ``GOOD``), return ``None`` so Home Assistant displays
      ``unknown`` instead of falsely showing a depleted filter (issue #590).
    """

    @property
    def native_value(self) -> int | None:
        water_filter = self.api.try_get_erd_value(self.erd_code)
        if water_filter is None:
            return None
        value = getattr(water_filter, self.erd_property, None)
        if not isinstance(value, int):
            return None
        sentinel = (
            _SENTINEL_PERCENT
            if self.erd_property == "percent_remaining"
            else _SENTINEL_DAYS
        )
        if value >= sentinel:
            if (
                isinstance(water_filter, FridgeWaterFilterStatus)
                and water_filter.status == ErdFilterStatus.EXPIRED
            ):
                return 0
            return None
        return value
