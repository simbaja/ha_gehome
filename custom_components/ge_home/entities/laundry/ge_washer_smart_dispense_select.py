"""Smart Dispense detergent dosage (ERD 0x20c2) as a select entity.

gehomesdk decodes 0x20c2 with a read-only converter, so writes are sent as the
raw 3-byte hex string (substance, flow bucket, dosage) straight to the client,
keeping the substance and bucket bytes the washer last reported.
"""
import logging
from typing import Any, List, Optional

from homeassistant.const import EntityCategory
from gehomesdk import ErdCode, ErdCodeType
from gehomesdk.erd.values.laundry import (
    ErdSmartDispenseAdjustabilityOption,
    ErdSmartDispenseDosageType,
)

from ...devices import ApplianceApi
from ..common import GeErdSelect, OptionsConverter

_LOGGER = logging.getLogger(__name__)

# The four settings the washer panel cycles through (Off -> Less -> More -> Auto).
_PANEL_DOSAGES = [
    ErdSmartDispenseDosageType.OFF,
    ErdSmartDispenseDosageType.LESS,
    ErdSmartDispenseDosageType.MORE,
    ErdSmartDispenseDosageType.AUTO,
]


class SmartDispenseDosageOptionsConverter(OptionsConverter):
    @property
    def options(self) -> List[str]:
        return [d.name.title() for d in _PANEL_DOSAGES]

    def from_option_string(self, value: str) -> Any:
        return ErdSmartDispenseDosageType[value.upper()]

    def to_option_string(self, value: Any) -> Optional[str]:
        if isinstance(value, ErdSmartDispenseAdjustabilityOption):
            return value.dosage.name.title()
        return None


class GeWasherSmartDispenseSelect(GeErdSelect):
    def __init__(self, api: ApplianceApi, erd_code: ErdCodeType = ErdCode.LAUNDRY_WASHER_SMART_DISPENSE_ADJUSTABILITY_OPTION):
        super().__init__(
            api,
            erd_code,
            SmartDispenseDosageOptionsConverter(),
            icon_override="mdi:cup-water",
            entity_category=EntityCategory.CONFIG,
        )

    @property
    def options(self) -> List[str]:  # type: ignore
        options = list(self._converter.options)
        # Show a non-panel value (e.g. Regular) if the washer reports one, so the state is never blank.
        current = self.current_option
        if current is not None and current not in options:
            options.append(current)
        return options

    async def async_select_option(self, option: str) -> None:
        if option == self.current_option:
            return
        dosage: ErdSmartDispenseDosageType = self._converter.from_option_string(option)
        current = self.appliance.get_erd_value(self.erd_code)
        substance = current.substance.value if isinstance(current, ErdSmartDispenseAdjustabilityOption) else 0
        bucket = current.bucket.value if isinstance(current, ErdSmartDispenseAdjustabilityOption) else 0
        raw = f"{substance:02X}{bucket:02X}{dosage.value:02X}"
        _LOGGER.debug("Setting Smart Dispense dosage to %s (raw %s)", option, raw)
        await self.appliance.client.async_set_erd_value(self.appliance, self.erd_code, raw)
