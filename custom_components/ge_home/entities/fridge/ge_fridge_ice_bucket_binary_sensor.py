"""Binary sensor for whether the ice bucket of a compartment is full."""

from gehomesdk import ErdCode
from homeassistant.const import EntityCategory

from ...protocols import ApplianceApiProtocol
from ..common import GeErdPropertyBinarySensor


class GeFridgeIceBucketBinarySensor(GeErdPropertyBinarySensor):
    """Whether the ice bucket of one compartment is full.

    Home Assistant has no device class for this, so the translation key supplies
    the "Full" and "Not full" labels. The state itself is still on or off.
    """

    _attr_translation_key = "ice_bucket"

    def __init__(self, api: ApplianceApiProtocol, compartment: str) -> None:
        """Initialize the sensor.

        Args:
            api: The appliance API.
            compartment: The compartment of the bucket, "fridge" or "freezer".
        """
        super().__init__(
            api,
            ErdCode.ICE_MAKER_BUCKET_STATUS,
            f"state_full_{compartment}",
            entity_category=EntityCategory.DIAGNOSTIC,
        )
        self._compartment = compartment

    @property
    def _short_name(self) -> str:
        if self.api.use_legacy_naming:
            return super()._short_name
        # The text sensor of the same property has the default name
        return f"Ice Bucket {self._compartment.title()}"
