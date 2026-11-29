from gehomesdk import ErdFilterStatus, FridgeWaterFilterStatus

from ..common import GeErdPropertySensor, GeErdSensor


class GeFridgeWaterFilterStatusSensor(GeErdSensor):
    """Water filter status sensor that reports Expired when sentinel values are present."""

    @property
    def native_value(self) -> str | int | float | None:  # type: ignore
        water_filter = self.api.try_get_erd_value(self.erd_code)
        if isinstance(water_filter, FridgeWaterFilterStatus) and (
            water_filter.percent_remaining >= 255
            or water_filter.days_remaining >= 65535
        ):
            return ErdFilterStatus.EXPIRED.stringify()
        return super().native_value


class GeFridgeWaterFilterPropertySensor(GeErdPropertySensor):
    """Water filter property sensor that maps 0xFF/0xFFFF sentinel values to 0."""

    @property
    def native_value(self) -> int | None:  # type: ignore
        water_filter = self.api.try_get_erd_value(self.erd_code)
        if water_filter is None:
            return None
        value = getattr(water_filter, self.erd_property, None)
        if not isinstance(value, int):
            return None
        sentinel = 255 if self.erd_property == "percent_remaining" else 65535
        return 0 if value >= sentinel else value
