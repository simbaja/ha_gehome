from typing import Generic, TypeVar

T = TypeVar("T")


class GeCcmCachedValue(Generic[T]):
    def __init__(self) -> None:
        self._set_value: T | None = None
        self._last_device_value: T | None = None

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
