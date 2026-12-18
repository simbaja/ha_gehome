"""Energy sensor for ERDs that report usage per reporting period."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorExtraStoredData,
    SensorStateClass,
)
from homeassistant.util import dt as dt_util

from .ge_erd_sensor import GeErdSensor


@dataclass
class PeriodicEnergyExtraStoredData(SensorExtraStoredData):
    """Restore data for the current period, kept in native units.

    Stored apart from the state so it survives a display-unit conversion
    (a kWh display would store "0.038" for 38 Wh) and an unavailable state,
    which carries no attributes.
    """

    last_value: float | None = None
    last_reset: datetime | None = None
    last_report_time: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return a dict representation of the period data."""
        data = super().as_dict()
        data["last_value"] = self.last_value
        data["last_reset"] = self.last_reset.isoformat() if self.last_reset else None
        data["last_report_time"] = self.last_report_time
        return data

    @classmethod
    def from_dict(cls, restored: dict[str, Any]) -> Self | None:
        """Initialize the period data from a dict, or None if it has no period."""
        last_value = _as_float(restored.get("last_value"))
        last_reset = _as_datetime(restored.get("last_reset"))
        if last_value is None or last_reset is None:
            return None
        last_report_time = restored.get("last_report_time")
        return cls(
            restored.get("native_value"),
            restored.get("native_unit_of_measurement"),
            last_value,
            last_reset,
            last_report_time if isinstance(last_report_time, str) else None,
        )


class GeErdPeriodicEnergySensor(GeErdSensor, RestoreSensor):  # pyright: ignore[reportIncompatibleVariableOverride]  # GeErdSensor overrides these as plain properties
    """Energy sensor whose value is the usage of the latest reporting period.

    GE's ERD spec defines ``RESOURCE_CUMULATIVE_ENERGY`` (0xd007) as a running
    total, but some fridges (``fridge.PER_HOUR_ENERGY_MODELS``) send the Wh
    used during the last reporting period (hourly) instead. Exposed as
    ``total_increasing``, every drop between hours is either counted as
    negative usage or misread as a meter reset, so the long-term statistics
    are wrong.

    Home Assistant models "usage since a point in time" as ``state_class:
    total`` with a ``last_reset`` that moves forward at the start of every
    period: each time it moves, the statistics start a new cycle at zero and
    add the full new value.

    A new period starts when the value changes or SmartHQ's report time for
    the ERD moves forward (``GeAppliance.get_erd_report_time``). The report
    time is the only way to tell a new hour with the same value as the last
    one from the cache replies the coordinator polls for every 30 s, which
    repeat the old value and time. With an older gehomesdk that has no report
    times, a repeated hour isn't counted.
    """

    _last_value: float | None = None
    _last_period_reset: datetime | None = None
    _last_report_time: str | None = None

    async def async_added_to_hass(self) -> None:
        """Restore the current period so a restart doesn't count it twice."""
        await super().async_added_to_hass()

        extra_data = await self.async_get_last_extra_data()
        if extra_data is None:
            return
        restored = PeriodicEnergyExtraStoredData.from_dict(extra_data.as_dict())
        if restored is None:
            return

        self._last_value = restored.last_value
        self._last_period_reset = restored.last_reset
        self._last_report_time = restored.last_report_time

    @property
    def extra_restore_state_data(self) -> PeriodicEnergyExtraStoredData:
        """Return the native value and the current period to restore."""
        return PeriodicEnergyExtraStoredData(
            self.native_value,
            self.native_unit_of_measurement,
            self._last_value,
            self._last_period_reset,
            self._last_report_time,
        )

    @property
    def last_reset(self) -> datetime | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return when the period behind the current value started being reported."""
        value = _as_float(self.native_value)
        if value is None:
            return self._last_period_reset

        report_time = self._report_time()
        report_at = _as_datetime(report_time)
        last_report_at = _as_datetime(self._last_report_time)
        # Without report times to compare (older gehomesdk, the first report
        # after an upgrade, or a value sent without one), only a value change
        # marks a new period. Times are compared parsed and must move forward,
        # so the same report in another format or replayed late isn't counted.
        newer_report = (
            report_at is not None
            and last_report_at is not None
            and report_at > last_report_at
        )

        if value != self._last_value or newer_report:
            self._last_period_reset = dt_util.utcnow()
        self._last_value = value
        # Track the latest time, or none: keeping an old time next to a value
        # that came without one would make its time, when it arrives, look new.
        if report_time is None or last_report_at is None or (
            report_at is not None and report_at >= last_report_at
        ):
            self._last_report_time = report_time
        return self._last_period_reset

    def _report_time(self) -> str | None:
        """Return SmartHQ's report time for this ERD, if the SDK provides it."""
        getter = getattr(self.appliance, "get_erd_report_time", None)
        if not callable(getter):
            return None
        report_time = getter(self.erd_code)
        return report_time if isinstance(report_time, str) else None

    def _get_state_class(self) -> SensorStateClass | None:
        # last_reset is only valid with TOTAL; Home Assistant raises otherwise.
        return SensorStateClass.TOTAL


def _as_float(value: object) -> float | None:
    """Return value as a float, or None when it isn't a number."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _as_datetime(value: object) -> datetime | None:
    """Return a stored timestamp as an aware UTC datetime."""
    if isinstance(value, datetime):
        return dt_util.as_utc(value)
    if isinstance(value, str):
        parsed = dt_util.parse_datetime(value)
        return dt_util.as_utc(parsed) if parsed is not None else None
    return None
