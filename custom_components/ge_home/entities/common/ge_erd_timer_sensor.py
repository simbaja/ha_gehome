from datetime import timedelta

from .ge_erd_sensor import GeErdSensor


class GeErdTimerSensor(GeErdSensor):
    """GE Entity for timer sensors"""

    async def set_timer(self, duration: timedelta) -> None:
        await self._async_set_erd_value(self.erd_code, duration)

    async def clear_timer(self) -> None:
        #There's a stupid issue in that if the timer has already expired, the beeping
        #won't turn off... I don't see any way around it though.
        await self._async_set_erd_value(self.erd_code, timedelta(seconds=0))
