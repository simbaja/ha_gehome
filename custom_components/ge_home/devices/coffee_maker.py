import logging

from gehomesdk import (
    ErdApplianceType,
    ErdCcmBrewSettings,
    ErdCcmGrindBrewSettings,
    ErdCode,
    GeAppliance,
)
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity import Entity

from ..entities import (
    GeCcmBrewCupsNumber,
    GeCcmBrewSettingsButton,
    GeCcmBrewStrengthSelect,
    GeCcmBrewTemperatureNumber,
    GeCcmGrindBrewCupsNumber,
    GeCcmGrindBrewStartButton,
    GeCcmGrindBrewStrengthSelect,
    GeCcmGrindBrewTemperatureNumber,
    GeCcmPotNotPresentBinarySensor,
    GeErdBinarySensor,
    GeErdButton,
    GeErdSensor,
    GeErdSwitch,
)
from ..protocols import GeCoordinatorProtocol
from .base import ApplianceApi

_LOGGER = logging.getLogger(__name__)


class CcmApi(ApplianceApi):
    """API class for Cafe Coffee Maker objects"""
    APPLIANCE_TYPE = ErdApplianceType.CAFE_COFFEE_MAKER

    def __init__(self, coordinator: GeCoordinatorProtocol, appliance: GeAppliance):
        super().__init__(coordinator, appliance)

        # Standard coffee maker entities (3-byte brew settings at 0x900b).
        # Only created when the appliance reports the corresponding ERD codes.
        self._brew_strengh_entity = None
        self._brew_temperature_entity = None
        self._brew_cups_entity = None

        # Grind and Brew entities (12-byte adhoc brew settings at 0x9051).
        # Only created when 0x9051 is present and the standard codes are absent.
        self._grind_brew_strength_entity = None
        self._grind_brew_temperature_entity = None
        self._grind_brew_cups_entity = None

        is_grind_and_brew = self.has_erd_code(ErdCode.CCM_GRIND_BREW_SETTINGS)
        self._is_grind_and_brew = is_grind_and_brew

        if self.has_erd_code(ErdCode.CCM_BREW_STRENGTH):
            self._brew_strengh_entity = GeCcmBrewStrengthSelect(self)
        if self.has_erd_code(ErdCode.CCM_BREW_TEMPERATURE):
            self._brew_temperature_entity = GeCcmBrewTemperatureNumber(self)
        if self.has_erd_code(ErdCode.CCM_BREW_CUPS):
            self._brew_cups_entity = GeCcmBrewCupsNumber(self)

        if is_grind_and_brew:
            self._grind_brew_strength_entity = GeCcmGrindBrewStrengthSelect(self)
            self._grind_brew_temperature_entity = GeCcmGrindBrewTemperatureNumber(self)
            self._grind_brew_cups_entity = GeCcmGrindBrewCupsNumber(self)

    def _has_command_erd(self, code: ErdCode) -> bool:
        """Return whether a write-only command ERD should get a button.

        Standard drip coffee makers (e.g. C7CDABSR) never report a value for
        command ERDs such as cancel brewing or start/cancel descaling, so
        ``has_erd_code`` is always false for them even though the commands
        work. Keep creating those buttons for drip models, as releases before
        2026.12.0 did, and only gate them on a reported value for Grind and
        Brew models.

        Args:
            code: The command ERD the button writes.

        Returns:
            True if a button for ``code`` should be created.
        """
        return not self._is_grind_and_brew or self.has_erd_code(code)

    def get_all_entities(self) -> list[Entity]:
        base_entities = super().get_all_entities()

        ccm_entities: list[Entity] = [
            GeErdBinarySensor(self, ErdCode.CCM_IS_BREWING, device_class_override=BinarySensorDeviceClass.RUNNING, entity_category=EntityCategory.DIAGNOSTIC),
            GeErdBinarySensor(self, ErdCode.CCM_OUT_OF_WATER, device_class_override=BinarySensorDeviceClass.PROBLEM, entity_category=EntityCategory.DIAGNOSTIC),
            GeCcmPotNotPresentBinarySensor(self, ErdCode.CCM_POT_PRESENT, device_class_override=BinarySensorDeviceClass.PROBLEM, entity_category=EntityCategory.DIAGNOSTIC),
        ]

        # Standard coffee maker entities — only add if the appliance reports
        # the corresponding ERD code.  The Grind and Brew does not have these.
        if self._brew_strengh_entity is not None:
            ccm_entities.append(self._brew_strengh_entity)
        if self._brew_temperature_entity is not None:
            ccm_entities.append(self._brew_temperature_entity)
        if self._brew_cups_entity is not None:
            ccm_entities.append(self._brew_cups_entity)

        if self.has_erd_code(ErdCode.CCM_BREW_SETTINGS):
            ccm_entities.append(GeCcmBrewSettingsButton(self))
        if self._has_command_erd(ErdCode.CCM_CANCEL_BREWING):
            ccm_entities.append(GeErdButton(self, ErdCode.CCM_CANCEL_BREWING))
        if self.has_erd_code(ErdCode.CCM_IS_DESCALING):
            ccm_entities.append(GeErdBinarySensor(self, ErdCode.CCM_IS_DESCALING, device_class_override=BinarySensorDeviceClass.RUNNING, entity_category=EntityCategory.DIAGNOSTIC))
        if self._has_command_erd(ErdCode.CCM_START_DESCALING):
            ccm_entities.append(GeErdButton(self, ErdCode.CCM_START_DESCALING, entity_category=EntityCategory.CONFIG))
        if self._has_command_erd(ErdCode.CCM_CANCEL_DESCALING):
            ccm_entities.append(GeErdButton(self, ErdCode.CCM_CANCEL_DESCALING, entity_category=EntityCategory.CONFIG))
        if self.has_erd_code(ErdCode.CCM_DESCALE_REMAINING_CYCLES):
            ccm_entities.append(GeErdSensor(self, ErdCode.CCM_DESCALE_REMAINING_CYCLES, icon_override="mdi:counter", entity_category=EntityCategory.DIAGNOSTIC))
        if self.has_erd_code(ErdCode.CCM_CURRENT_WATER_TEMPERATURE):
            ccm_entities.append(GeErdSensor(self, ErdCode.CCM_CURRENT_WATER_TEMPERATURE, entity_category=EntityCategory.DIAGNOSTIC))

        # Grind and Brew specific entities
        ccm_entities.append(
            GeErdSwitch(
                self,
                ErdCode.CCM_GRINDER_SETTING,
                icon_on_override="mdi:coffee-grinder",
                icon_off_override="mdi:coffee-grinder-outline",
                entity_category=EntityCategory.CONFIG,
            )
        )
        ccm_entities.append(
            GeErdBinarySensor(
                self,
                ErdCode.CCM_BREW_BASKET_MISSING,
                device_class_override=BinarySensorDeviceClass.PROBLEM,
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )
        ccm_entities.append(
            GeErdBinarySensor(
                self,
                ErdCode.ESPRESSO_EMPTY_WASTE_BIN,
                device_class_override=BinarySensorDeviceClass.PROBLEM,
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )
        ccm_entities.append(
            GeErdBinarySensor(
                self,
                ErdCode.ESPRESSO_GRIND_HOPPER_PRESENT,
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )

        # Grind and Brew brew control entities (12-byte adhoc settings at 0x9051)
        if (
            self._grind_brew_strength_entity is not None
            and self._grind_brew_temperature_entity is not None
            and self._grind_brew_cups_entity is not None
        ):
            ccm_entities.append(self._grind_brew_strength_entity)
            ccm_entities.append(self._grind_brew_temperature_entity)
            ccm_entities.append(self._grind_brew_cups_entity)
            ccm_entities.append(GeCcmGrindBrewStartButton(self))

        entities = base_entities + ccm_entities
        return entities

    async def start_brewing(self) -> None:
        """Aggregate brew settings and start brewing.

        For standard coffee makers, this writes a 3-byte ErdCcmBrewSettings
        to ERD 0x900b.  For the Grind and Brew, this assembles a 12-byte
        payload from the strength/temperature/cups entities and writes it
        to ERD 0x9051, preserving existing toggle/bloom bytes from the
        current device value.
        """
        if self._brew_cups_entity is not None and self._brew_strengh_entity is not None and self._brew_temperature_entity is not None:
            new_mode = ErdCcmBrewSettings(self._brew_cups_entity.native_value,
                                          self._brew_strengh_entity.brew_strength,
                                          self._brew_temperature_entity.native_value)
            await self.async_set_erd_value(ErdCode.CCM_BREW_SETTINGS, new_mode)
        elif (
            self._grind_brew_strength_entity is not None
            and self._grind_brew_temperature_entity is not None
            and self._grind_brew_cups_entity is not None
        ):
            await self._start_grind_brew()
        else:
            raise ServiceValidationError(
                "Cannot start brewing: brew settings entities are not available for this model"
            )

    async def _start_grind_brew(self) -> None:
        """Assemble the Grind and Brew settings and write to 0x9051."""
        assert self._grind_brew_strength_entity is not None
        assert self._grind_brew_temperature_entity is not None
        assert self._grind_brew_cups_entity is not None

        current: ErdCcmGrindBrewSettings | None = self.try_get_erd_value(
            ErdCode.CCM_GRIND_BREW_SETTINGS
        )
        cups = int(self._grind_brew_cups_entity.native_value or 6)
        new_settings = ErdCcmGrindBrewSettings(
            gold_toggle=current.gold_toggle if current else False,
            bloom_toggle=current.bloom_toggle if current else False,
            single_toggle=current.single_toggle if current else False,
            brew_strength=self._grind_brew_strength_entity.brew_strength,
            brew_temperature=int(self._grind_brew_temperature_entity.native_value or 200),
            ounces=cups * 2,
            number_of_cups=cups,
            bloom_time=current.bloom_time if current else 0,
            raw_value=current.raw_value if current else None,
        )
        _LOGGER.info("Starting Grind and Brew with settings: %s", new_settings)
        await self.async_set_erd_value(
            ErdCode.CCM_GRIND_BREW_SETTINGS, new_settings
        )
