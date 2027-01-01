"""Deliver synthetic SDK callbacks to the wine chiller tests without a network."""

from collections.abc import Awaitable, Callable
from unittest.mock import MagicMock

from gehomesdk import EVENT_APPLIANCE_UPDATE_RECEIVED, ErdCode

_Handler = Callable[[object], Awaitable[None]]


class ChillerEvents:
    """Simulate the SDK updating the cache before notifying listeners."""

    def __init__(self, appliance: MagicMock, values: dict[ErdCode, object]) -> None:
        self.appliance = appliance
        self.values = values
        self.handlers: dict[str, _Handler] = {}
        appliance.client = self
        self.loop = None

    def add_event_handler(self, event: str, handler: _Handler) -> None:
        assert event not in self.handlers
        self.handlers[event] = handler

    def remove_event_handler(self, event: str, handler: _Handler) -> None:
        assert self.handlers.pop(event) is handler

    async def publish(self, code: ErdCode, value: object, *, snapshot: bool = False) -> None:
        self.values[code] = value
        changes = self.values if snapshot else {code: value}
        await self.handlers[EVENT_APPLIANCE_UPDATE_RECEIVED]((self.appliance, changes))
