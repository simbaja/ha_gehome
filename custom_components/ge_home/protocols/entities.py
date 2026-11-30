"""Protocol definitions for entity interfaces used by integration services."""

from datetime import timedelta
from typing import Protocol


class TimerEntityProtocol(Protocol):
    """Protocol for entities supporting the set_timer service."""

    async def set_timer(self, duration: timedelta) -> None:
        """Set the timer duration."""
        ...


class IntValueEntityProtocol(Protocol):
    """Protocol for entities supporting the set_int_value service."""

    async def set_value(self, value: object) -> None:
        """Set the integer ERD value."""
        ...
