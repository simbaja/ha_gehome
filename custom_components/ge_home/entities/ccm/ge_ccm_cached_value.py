from typing import TypeVar

T = TypeVar("T")


class GeCcmCachedValue[T]:
    # Class-level defaults instead of an __init__: subclasses also inherit from
    # an HA entity base, and calling GeCcmCachedValue[T].__init__(self) on the
    # subscripted alias raises TypeError at runtime (#591).
    _set_value: T | None = None
    _last_device_value: T | None = None

    def get_value(self, device_value: T | None) -> T | None:
        # If the last device value is different from the current one, return the device value which overrides the set value
        if self._last_device_value != device_value:
            self._last_device_value = device_value
            self._set_value = None
            return device_value

        if self._set_value is not None:
            return self._set_value

        return device_value

    def set_value(self, value: T) -> None:
        self._set_value = value
