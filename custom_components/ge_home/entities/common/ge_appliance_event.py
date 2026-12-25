"""Event entity for GE Home appliance notifications and command responses."""

from dataclasses import dataclass, field
from datetime import datetime
import logging
from typing import Any, cast

from homeassistant.components.event import (
    EventDeviceClass,
    EventEntity,
    EventExtraStoredData,
)
from homeassistant.util import dt as dt_util
from propcache.api import cached_property

from ...const import DOMAIN
from ...protocols import ApplianceApiProtocol
from .ge_entity import GeEntity

_LOGGER = logging.getLogger(__name__)

ALERT_TYPE_PREFIX = "cloud.smarthq.alert."
BASELINE_EVENT_TYPES: tuple[str, ...] = (
    "alert",
    "notification",
    "message",
    "command_response",
)


def normalize_alert_event_type(raw_type: str) -> str:
    """Normalize a SmartHQ alert type token into an HA event_type string.

    Strips the leading ``cloud.smarthq.alert.`` prefix while keeping the full
    remainder so distinct subtypes (e.g. ``endofcycle.minutesleft.5`` vs
    ``contractormode.disabled``) never collide.
    """
    cleaned = raw_type.strip()
    if cleaned.startswith(ALERT_TYPE_PREFIX):
        return cleaned[len(ALERT_TYPE_PREFIX) :]
    return cleaned


def _empty_str_dict() -> dict[str, str]:
    return {}


@dataclass
class GeApplianceEventStoredData(EventExtraStoredData):
    """Persisted event entity state plus last seen timestamp per event type."""

    last_event_times: dict[str, str] = field(default_factory=_empty_str_dict)


class GeApplianceEvent(GeEntity, EventEntity):
    """Event entity representing transient alerts and events for an appliance."""

    def __init__(self, api: ApplianceApiProtocol) -> None:
        super().__init__(api)
        self._attr_event_types: list[str] = list(BASELINE_EVENT_TYPES)
        # Tracks the latest timestamp fired per event_type to suppress duplicate
        # deliveries across reconnects, message-history polls, and HA restarts.
        self._last_event_times: dict[str, datetime] = {}

    @property
    def icon(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return "mdi:bell-ring-outline"

    @cached_property
    def device_class(self) -> EventDeviceClass | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return None

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().available

    @cached_property
    def unique_id(self) -> str:
        return f"{DOMAIN}_{self.entity_identifier}_event"

    @cached_property
    def name(self) -> str | None:
        return self._format_name("Event")

    @property
    def extra_restore_state_data(self) -> GeApplianceEventStoredData:
        base = super().extra_restore_state_data
        return GeApplianceEventStoredData(
            base.last_event_type,
            base.last_event_attributes,
            {key: ts.isoformat() for key, ts in self._last_event_times.items()},
        )

    async def async_added_to_hass(self) -> None:
        """Restore previous event state and deduplication timestamps."""
        await EventEntity.async_added_to_hass(self)
        await GeEntity.async_added_to_hass(self)
        stored = await self.async_get_last_extra_data()
        if stored is None:
            return
        raw_times: object = stored.as_dict().get("last_event_times")
        if not isinstance(raw_times, dict):
            return
        for key, value in cast(dict[object, object], raw_times).items():
            if isinstance(key, str) and isinstance(value, str):
                parsed = dt_util.parse_datetime(value)
                if parsed is not None:
                    self._last_event_times[key] = parsed

    def handle_appliance_event(
        self,
        event_type: str,
        attributes: dict[str, Any] | None = None,
        *,
        event_time: str | None = None,
        active: bool = True,
    ) -> bool:
        """Record and emit a transient appliance event if not a duplicate.

        Args:
            event_type: Normalized event type name.
            attributes: Optional JSON-serializable attributes for the event.
            event_time: Optional ISO timestamp string used for deduplication.
            active: When False (e.g. a clear notification), do not trigger.

        Returns:
            True if the event was triggered, False if filtered or deduplicated.
        """
        if not active or not event_type:
            return False

        if isinstance(event_time, str):
            parsed_time = dt_util.parse_datetime(event_time)
            if parsed_time is not None:
                last_time = self._last_event_times.get(event_type)
                if last_time is not None and parsed_time <= last_time:
                    _LOGGER.debug(
                        "Skipping duplicate event %s at %s for %s",
                        event_type,
                        event_time,
                        self.unique_id,
                    )
                    return False
                self._last_event_times[event_type] = parsed_time

        if event_type not in self._attr_event_types:
            # SmartHQ alert types are open-ended and model-specific; learn new
            # ones dynamically so EventEntity._trigger_event never rejects them.
            self._attr_event_types = [*self._attr_event_types, event_type]

        self._trigger_event(event_type, attributes)
        if self.added and self.enabled:
            self.async_write_ha_state()
        return True
