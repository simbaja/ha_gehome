"""Smart Dispense detergent dosage (ERD 0x20c2) as a select entity.

0x20c2 (LAUNDRY_WASHER_SMART_DISPENSE_ADJUSTABILITY_OPTION) is read-only.
Changes are written to 0x20c1
(LAUNDRY_WASHER_SMART_DISPENSE_ADJUSTABILITY_REQUEST), preserving the
substance and flow bucket bytes the washer last reported.
"""
import logging
from typing import Any

from gehomesdk import ErdCode, ErdCodeType
from gehomesdk.erd.values.laundry import (
    ErdSmartDispenseAdjustabilityOption,
    ErdSmartDispenseDosageType,
)
from homeassistant.const import EntityCategory

from ...protocols import ApplianceApiProtocol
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
    def options(self) -> list[str]:
        return [d.name.replace("_", " ").title() for d in _PANEL_DOSAGES]

    def from_option_string(self, value: str) -> Any:
        return ErdSmartDispenseDosageType[value.upper().replace(" ", "_")]

    def to_option_string(self, value: Any) -> str | None:
        if isinstance(value, ErdSmartDispenseAdjustabilityOption):
            return value.dosage.name.replace("_", " ").title()
        return None


class GeWasherSmartDispenseSelect(GeErdSelect):
    def __init__(
        self,
        api: ApplianceApiProtocol,
        erd_code: ErdCodeType = ErdCode.LAUNDRY_WASHER_SMART_DISPENSE_ADJUSTABILITY_OPTION,
    ):
        super().__init__(
            api,
            erd_code,
            SmartDispenseDosageOptionsConverter(),
            icon_override="mdi:cup-water",
            control_erd_code=ErdCode.LAUNDRY_WASHER_SMART_DISPENSE_ADJUSTABILITY_REQUEST,
            entity_category=EntityCategory.CONFIG,
        )

    @property
    def options(self) -> list[str]:  # pyright: ignore[reportIncompatibleVariableOverride]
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
        current = self.api.try_get_erd_value(self.erd_code)
        if isinstance(current, ErdSmartDispenseAdjustabilityOption):
            request = ErdSmartDispenseAdjustabilityOption(
                substance=current.substance,
                bucket=current.bucket,
                dosage=dosage,
            )
        else:
            request = ErdSmartDispenseAdjustabilityOption(dosage=dosage)
        _LOGGER.debug("Setting Smart Dispense dosage to %s (%s)", option, request)
        await self._async_set_erd_value(
            ErdCode.LAUNDRY_WASHER_SMART_DISPENSE_ADJUSTABILITY_REQUEST,
            request,
        )
