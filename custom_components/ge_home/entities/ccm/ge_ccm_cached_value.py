"""Mixin that lets a coffee maker (CCM) entity hold a user-chosen brew setting.

Brew strength, cups and temperature are only sent to the appliance when a brew
starts, so the value the user picks in Home Assistant is cached here until the
appliance reports a different value of its own.
"""


class GeCcmCachedValue[T]:
    """Cache a user-set value until the appliance reports a new device value.

    Subclasses also inherit from a Home Assistant entity base, so this mixin
    deliberately has no ``__init__`` (calling ``GeCcmCachedValue[T].__init__``
    on the subscripted alias raises ``TypeError``, #591) and avoids method names
    the entity bases define (``NumberEntity.set_value`` is final and raises
    ``NotImplementedError``).
    """

    _set_value: T | None = None
    _last_device_value: T | None = None

    def get_value(self, device_value: T | None) -> T | None:
        """Return the cached value, or the device value once it changes.

        Args:
            device_value: The value the appliance currently reports.

        Returns:
            The device value if it differs from the last one seen (which also
            clears the cache), otherwise the cached value when one is set,
            otherwise the device value.
        """
        if self._last_device_value != device_value:
            self._last_device_value = device_value
            self._set_value = None
            return device_value

        if self._set_value is not None:
            return self._set_value

        return device_value

    def cache_value(self, value: T) -> None:
        """Cache a user-chosen value until the appliance reports a new one.

        Args:
            value: The value chosen in Home Assistant.
        """
        self._set_value = value
