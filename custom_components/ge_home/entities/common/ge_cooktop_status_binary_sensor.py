from typing import cast

from gehomesdk import CooktopStatus
from gehomesdk.erd.values.cooktop.burner import Burner

from .ge_erd_binary_sensor import GeErdBinarySensor


class GeCooktopStatusBinarySensor(GeErdBinarySensor):
    """Binary sensor that reports if any cooktop burner is active."""

    @property
    def is_on(self) -> bool | None:
        """Return True when any burner that exists is reported as on."""
        try:
            status = self.appliance.get_erd_value(self.erd_code)
        except KeyError:
            return None

        if status is None:
            return None

        if not isinstance(status, CooktopStatus):
            return self._boolify(status)

        burners = cast(dict[str, Burner], status.burners or {})  # pyright: ignore[reportUnknownMemberType]

        for burner in burners.values():
            exists = getattr(burner, "exists", False)
            is_on = self._boolify(getattr(burner, "on", None))
            if exists and is_on:
                return True

        return status.boolify()
