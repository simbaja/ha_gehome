"""Home Assistant entities for confirmed single-door, dual-zone wine chillers."""

import asyncio
from collections.abc import Callable
from typing import Literal

from gehomesdk import (
    EVENT_APPLIANCE_UPDATE_RECEIVED,
    EVENT_DISCONNECTED,
    ErdApplianceType,
    ErdCode,
    ErdCodeType,
    FridgeModelInfo,
    FridgeSetPointLimits,
    FridgeSetPoints,
    GeAppliance,
)
from homeassistant.helpers.entity import Entity

from ..entities.fridge import (
    GeWineChillerDoorBinarySensor,
    GeWineChillerDoorStatusSensor,
    GeWineChillerZone,
    GeWineChillerZoneSensor,
)
from ..exceptions import HaCannotConnect
from ..protocols import GeCoordinatorProtocol
from .fridge import FridgeApi

_SYNC_TIMEOUT = 15
_SETTING = ErdCode.TEMPERATURE_SETTING


class WineChillerApi(FridgeApi):
    """Reuse refrigerator capabilities with the verified Café compartment layout."""

    APPLIANCE_TYPE = ErdApplianceType.WINE_CHILLER
    _model_info_name = "Model Info"

    def __init__(self, coordinator: GeCoordinatorProtocol, appliance: GeAppliance) -> None:
        super().__init__(coordinator, appliance)
        self._zone_lock = asyncio.Lock()
        self._generation = 0
        self._needs_refresh = False

    async def async_adjust_zones(self, build_pair: Callable[[], FridgeSetPoints]) -> None:
        """Read both targets under one lock and wait for the shared SDK cache."""
        generation = self._generation
        async with self._zone_lock:
            if generation != self._generation or not self.available:
                raise HaCannotConnect("Wine chiller state changed. Check both targets and retry.")
            if self._needs_refresh:
                await self._sync_targets(None)
                self._needs_refresh = False

            pair = build_pair()
            if pair == self.try_get_erd_value(_SETTING):
                return
            await self._sync_targets(pair)

    async def _sync_targets(self, pair: FridgeSetPoints | None) -> None:
        """Send a pair, or request a snapshot after an uncertain write."""
        appliance = self.appliance
        client = appliance.client
        ready = asyncio.Event()
        failed = False
        expected = pair
        original = self.try_get_erd_value(_SETTING)

        async def updated(data: tuple[GeAppliance, dict[ErdCodeType, object]]) -> None:
            nonlocal failed, expected
            device, changes = data
            if device is not appliance:
                return
            # The SDK schedules callbacks. Its cache can advance before this one runs.
            for code, value in changes.items():
                if device.translate_erd_code(code) == _SETTING:
                    current = device.decode_erd_value(_SETTING, value) if isinstance(value, str) else value
                    break
            else:
                return
            if pair is None:
                # A late single-ERD acknowledgement cannot establish a fresh baseline.
                if len(changes) < 2:
                    return
                if isinstance(current, FridgeSetPoints):
                    expected = current
                else:
                    failed = True
            elif current == original:
                return
            elif current != pair:
                failed = True
            ready.set()

        async def disconnected(_: object) -> None:
            nonlocal failed
            failed = True
            ready.set()

        client.add_event_handler(EVENT_APPLIANCE_UPDATE_RECEIVED, updated)
        client.add_event_handler(EVENT_DISCONNECTED, disconnected)
        try:
            async with asyncio.timeout(_SYNC_TIMEOUT):
                if pair is None:
                    await appliance.async_request_update()
                else:
                    await self.async_set_erd_value(_SETTING, pair)
                await ready.wait()
            if (
                failed
                or not self.available
                or self.appliance is not appliance
                or appliance.client is not client
                or self.try_get_erd_value(_SETTING) != expected
            ):
                raise HaCannotConnect("Wine chiller setpoints changed during synchronization")
        except (Exception, asyncio.CancelledError) as err:
            # Discard queued adjustments. Never replay a possibly transmitted command.
            self._generation += 1
            self._needs_refresh = True
            if isinstance(err, (TimeoutError, OSError)):
                raise HaCannotConnect("Unable to synchronize wine chiller setpoints") from err
            raise
        finally:
            client.remove_event_handler(EVENT_DISCONNECTED, disconnected)
            client.remove_event_handler(EVENT_APPLIANCE_UPDATE_RECEIVED, updated)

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
