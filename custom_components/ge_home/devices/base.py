import asyncio
import logging
from typing import Any

import aiohttp
from gehomesdk import (
    ERD_BRAND_NAME_MAP,
    ErdApplianceType,
    ErdBrand,
    ErdCode,
    ErdCodeType,
    GeAppliance,
    GeAuthFailedError,
    GeGeneralServerError,
    GeNotAuthenticatedError,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.entity import Entity
from propcache.api import cached_property

from ..const import (
    DEFAULT_DEVICE_IDENTIFIER_EXISTING,
    DEVICE_IDENTIFIER_MAC_OR_SERIAL,
    DOMAIN,
)
from ..exceptions import HaAuthError, HaCannotConnect
from ..protocols import GeCoordinatorProtocol
from .const import BRAND_FIRST_LETTER_MAP, BRAND_SPECIAL_PREFIXES

_LOGGER = logging.getLogger(__name__)


def is_valid_serial(serial: str | None) -> bool:
    """Whether a serial number is usable as an identifier.

    Rejects blank/whitespace-only values, all-zero values, and values
    containing non-printable characters (e.g. certificate data on ERD
    0x0002, see #502)."""
    if not serial or serial.isspace():
        return False
    try:
        if int(serial) == 0:
            return False
    except (TypeError, ValueError):
        pass
    return serial.isprintable()


def _is_valid_mac(mac: str | None) -> bool:
    """Whether a MAC address is usable as an identifier."""
    return bool(mac) and not mac.isspace()

class ApplianceApi:
    """
    API class to represent a single physical device.

    Since a physical device can have many entities, we"ll pool common elements here
    """
    APPLIANCE_TYPE: ErdApplianceType | None = None

    def __init__(self, coordinator: GeCoordinatorProtocol, appliance: GeAppliance):
        if not appliance.initialized:
            raise RuntimeError("Appliance not ready")
        self._appliance = appliance
        self._loop: asyncio.AbstractEventLoop | None = appliance.client.loop
        self._hass = coordinator.hass
        self.coordinator: GeCoordinatorProtocol = coordinator
        self.initial_update = False
        self._pinned_identifier: str | None = None
        self._entities: dict[tuple[str, str], Entity] = {}
        # Home Assistant's ID of this appliance's device, once it is registered
        self.device_id: str | None = None

    @property
    def hass(self) -> HomeAssistant:
        return self._hass

    @property
    def loop(self) -> asyncio.AbstractEventLoop | None:
        if self._loop is None:
            self._loop = self._appliance.client.loop
        return self._loop

    @property
    def appliance(self) -> GeAppliance:
        return self._appliance

    @appliance.setter
    def appliance(self, value: GeAppliance):
        self._appliance = value

    @property
    def available(self) -> bool:
        return self.appliance.available and self.coordinator.online

    @cached_property
    def serial_number(self) -> str:
        return self.appliance.get_erd_value(ErdCode.SERIAL_NUMBER)

    @cached_property
    def mac_addr(self) -> str:
        return self.appliance.mac_addr

    @cached_property
    def serial_or_mac(self) -> str:
        """Prefer the serial number, falling back to the MAC address."""
        if is_valid_serial(self.serial_number):
            return self.serial_number
        if self.serial_number and not self.serial_number.isprintable():
            _LOGGER.warning(
                "Serial number for %s contains non-printable characters "
                "(possible certificate data on ERD 0x0002); falling back to MAC address.",
                self.mac_addr,
            )
        return self.mac_addr

    @cached_property
    def mac_or_serial(self) -> str:
        """Prefer the MAC address, falling back to the serial number."""
        if _is_valid_mac(self.mac_addr):
            return self.mac_addr
        if is_valid_serial(self.serial_number):
            _LOGGER.warning(
                "MAC address for appliance (serial %s) is missing or unusual; "
                "falling back to serial number for entity identifiers.",
                self.serial_number,
            )
            return self.serial_number
        # Last resort - MAC is the coordinator/registry key even if unusual.
        _LOGGER.warning(
            "Both MAC address (%r) and serial number (%r) are missing or "
            "unusual; using MAC address as the entity identifier anyway.",
            self.mac_addr,
            self.serial_number,
        )
        return self.mac_addr

    @property
    def device_identifier_mode(self) -> str:
        """Resolve the configured device identifier mode from the coordinator."""
        return self.coordinator.device_identifier_mode or DEFAULT_DEVICE_IDENTIFIER_EXISTING

    @property
    def entity_identifier(self) -> str:
        """The identifier used for entity unique_ids and friendly names.

        Dispatches based on the per-config-entry device identifier mode.
        Both modes fall back to the other identifier when the preferred
        value is unavailable. An identifier pinned by the coordinator wins, so
        a serial that comes and goes cannot change existing unique_ids."""
        if self._pinned_identifier is not None:
            return self._pinned_identifier
        if self.device_identifier_mode == DEVICE_IDENTIFIER_MAC_OR_SERIAL:
            return self.mac_or_serial
        return self.serial_or_mac

    def pin_entity_identifier(self, identifier: str) -> None:
        """Fix the identifier used for this appliance's entities.

        Must be called before the entities are built, as they cache their
        unique_ids.

        Args:
            identifier: The serial number or MAC address to use.
        """
        self._pinned_identifier = identifier

    @property
    def use_legacy_naming(self) -> bool:
        """Return True if entity names should use the legacy device identifier prefix."""
        return self.coordinator.use_legacy_naming

    @cached_property
    def brand_id(self) -> ErdBrand:
        """Resolve the appliance brand, inferring from the model number when
        the BRAND ERD is absent or unknown."""
        b: ErdBrand | None = self.try_get_erd_value(ErdCode.BRAND)

        if b in (None, ErdBrand.UNKNOWN, ErdBrand.NOT_DEFINED):
            inferred = self._infer_brand_from_model(self.model_number)
            b = inferred or ErdBrand.GE

        return b

    @cached_property
    def brand(self) -> str:
        return ERD_BRAND_NAME_MAP.get(self.brand_id, 'GE')

    @property
    def is_fisher_paykel(self) -> bool:
        """Whether this appliance is Fisher & Paykel branded.

        F&P appliances differ from GE here: metric-market F&P models report
        their raw ERD temperatures in Celsius, whereas GE appliances always
        report Fahrenheit (and may report a METRIC unit while still sending
        Fahrenheit).  Used to decide whether the device's TEMPERATURE_UNIT can
        be trusted for temperature reporting."""
        return self.brand_id in (ErdBrand.FISHER_PAYKEL, ErdBrand.HEIER_FPA)
    
    @cached_property
    def model_number(self) -> str:
        return self.appliance.get_erd_value(ErdCode.MODEL_NUMBER)

    @property
    def sw_version(self) -> str:
        appVer = self.try_get_erd_value(ErdCode.APPLIANCE_SW_VERSION)
        wifiVer = self.try_get_erd_value(ErdCode.WIFI_MODULE_SW_VERSION)

        return 'Appliance=' + str(appVer or 'Unknown') + '/Wifi=' + str(wifiVer or 'Unknown')

    @cached_property
    def name(self) -> str:
        appliance_type = self.appliance.appliance_type
        if appliance_type is None or appliance_type == ErdApplianceType.UNKNOWN:
            appliance_type = "Appliance"
        else:
            appliance_type = appliance_type.name.replace("_", " ").title()
        return f"{self.brand} {appliance_type} {self.entity_identifier}"

    def _device_fields(self) -> dict[str, Any]:
        """Return the registry fields of this appliance's device.

        A plain dictionary, because DeviceInfo is a TypedDict before Home
        Assistant 2026.11 and a dataclass, which cannot be unpacked, after."""
        # The serial can be missing at startup, which must not stop the entities
        # from being added.
        serial = self.try_get_erd_value(ErdCode.SERIAL_NUMBER)

        return {
            "identifiers": {(DOMAIN, self.mac_addr)},
            "serial_number": serial if is_valid_serial(serial) else None,
            "name": self.name,
            "manufacturer": self.brand,
            "model": self.model_number,
            "sw_version": self.sw_version,
        }

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device info of the appliance itself."""
        return DeviceInfo(**self._device_fields())

    def register_device(self, config_entry_id: str) -> None:
        """Register the appliance's device and remember its ID.

        Child devices refer to their parent by its ID, and the platforms add
        their entities in no particular order, so the parent has to exist before
        any entity is added.

        Args:
            config_entry_id: The config entry that owns the appliance.
        """
        device = dr.async_get(self.hass).async_get_or_create(  # pyright: ignore[reportUnknownMemberType]
            config_entry_id=config_entry_id, **self._device_fields()
        )
        self.device_id = device.id

    def native_entity_name(self, name: str) -> str | None:
        """Return the name an entity has with native naming.

        Native names are shown after the name of the device, so appliances
        override this to drop what the device already says. None makes the
        entity use the name of its device alone.

        Args:
            name: The default name, derived from the ERD.
        """
        return name

    def entity_device_info(self, entity: Entity) -> DeviceInfo | ChildDeviceInfo:
        """Return the device an entity belongs to.

        Appliances with parts that are child devices override this.

        Args:
            entity: One of this appliance's entities.
        """
        return self.device_info

    @property
    def entities(self) -> list[Entity]:       
        return list(self._entities.values())

    def get_all_entities(self) -> list[Entity]:
        """Create Entities for this device."""
        return self.get_base_entities()

    def get_superseded_entities(self) -> list[Entity]:
        """Create the entities that only repeat another entity.

        They are kept for existing installs that have them enabled, so that
        dashboards and automations do not break. New installs do not get them,
        and disabled ones are removed.
        """
        return []

    def get_base_entities(self) -> list[Entity]:
        """Create base entities (i.e. common between all appliances)."""
        from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass

        from ..entities import (
            GeApplianceEvent,
            GeErdPropertySensor,
            GeErdSensor,
            GeErdSwitch,
        )
        entities: list[Entity] = [
            GeApplianceEvent(self),
            GeErdSensor(
                self,
                ErdCode.CLOCK_TIME,
                entity_category=EntityCategory.DIAGNOSTIC,
                entity_registry_enabled_default=False,
            ),
            GeErdSwitch(self, ErdCode.SABBATH_MODE),
        ]

        # Resource monitoring sensors - available on supported appliances
        # build_entities_list filters these against known_properties automatically
        entities += [
            GeErdSensor(
                self,
                ErdCode.RESOURCE_DEMAND_RESPONSE_STATE,
                entity_category=EntityCategory.DIAGNOSTIC,
                entity_registry_enabled_default=False,
            ),
            GeErdSensor(self, ErdCode.RESOURCE_CUMULATIVE_ENERGY,
                uom_override="Wh",
                device_class_override=SensorDeviceClass.ENERGY,
                state_class_override=SensorStateClass.TOTAL_INCREASING,
                entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.RESOURCE_CUMULATIVE_COLD_WATER_LITERS,
                uom_override="L",
                device_class_override=SensorDeviceClass.WATER,
                state_class_override=SensorStateClass.TOTAL_INCREASING,
                entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.RESOURCE_CUMULATIVE_HOT_WATER_LITERS,
                uom_override="L",
                device_class_override=SensorDeviceClass.WATER,
                state_class_override=SensorStateClass.TOTAL_INCREASING,
                entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.RESOURCE_CUMULATIVE_GAS_CUBIC_FEET,
                uom_override="ft³",
                device_class_override=SensorDeviceClass.GAS,
                state_class_override=SensorStateClass.TOTAL_INCREASING,
                entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.RESOURCE_CUMULATIVE_ENERGY_WH,
                uom_override="Wh",
                device_class_override=SensorDeviceClass.ENERGY,
                state_class_override=SensorStateClass.TOTAL_INCREASING,
                entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.RESOURCE_CUMULATIVE_COLD_WATER_ML,
                uom_override="mL",
                device_class_override=SensorDeviceClass.WATER,
                state_class_override=SensorStateClass.TOTAL_INCREASING,
                entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.RESOURCE_CUMULATIVE_HOT_WATER_ML,
                uom_override="mL",
                device_class_override=SensorDeviceClass.WATER,
                state_class_override=SensorStateClass.TOTAL_INCREASING,
                entity_category=EntityCategory.DIAGNOSTIC),
            GeErdSensor(self, ErdCode.RESOURCE_GAS_TYPE, entity_category=EntityCategory.DIAGNOSTIC),
        ]

        entities.append(
            GeErdPropertySensor(
                self,
                ErdCode.RESOURCE_DSM_POWER_USAGE,
                "instantaneous_power_w",
                uom_override="W",
                device_class_override=SensorDeviceClass.POWER,
                state_class_override=SensorStateClass.MEASUREMENT,
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )

        return entities

    @staticmethod
    def _entity_key(entity: Entity) -> tuple[str, str] | None:
        """Return a (platform, unique_id) key matching HA's entity registry scope.

        Keying solely by unique_id drops cross-platform entities that share an
        ERD (e.g., GeErdTimerSensor + GeErdTimerNumber, or GeOvenLightLevelSelect
        + GeOvenLight). Scoping by HA platform base preserves deduplication
        within a platform while allowing different platforms to coexist.
        """
        if entity.unique_id is None:
            return None
        from homeassistant.components.binary_sensor import BinarySensorEntity
        from homeassistant.components.button import ButtonEntity
        from homeassistant.components.climate import ClimateEntity
        from homeassistant.components.event import EventEntity
        from homeassistant.components.fan import FanEntity
        from homeassistant.components.humidifier import HumidifierEntity
        from homeassistant.components.light import LightEntity
        from homeassistant.components.number import NumberEntity
        from homeassistant.components.select import SelectEntity
        from homeassistant.components.sensor import SensorEntity
        from homeassistant.components.switch import SwitchEntity
        from homeassistant.components.valve import ValveEntity
        from homeassistant.components.water_heater import WaterHeaterEntity

        for platform, base_cls in (
            ("binary_sensor", BinarySensorEntity),
            ("sensor", SensorEntity),
            ("switch", SwitchEntity),
            ("select", SelectEntity),
            ("number", NumberEntity),
            ("button", ButtonEntity),
            ("light", LightEntity),
            ("fan", FanEntity),
            ("climate", ClimateEntity),
            ("water_heater", WaterHeaterEntity),
            ("humidifier", HumidifierEntity),
            ("event", EventEntity),
            ("valve", ValveEntity),
        ):
            if isinstance(entity, base_cls):
                return (platform, entity.unique_id)
        return (type(entity).__name__, entity.unique_id)

    def build_entities_list(self) -> None:
        """Build the entities list, adding anything new."""
        from ..entities import GeErdButton, GeErdClearTimerButton, GeErdEntity
        superseded = self.get_superseded_entities()
        entities = [
            e for e in self.get_all_entities() + superseded
            if not isinstance(e, GeErdEntity)
            or (isinstance(e, GeErdButton) and not isinstance(e, GeErdClearTimerButton))
            or e.erd_code in self.appliance.known_properties
        ]

        for entity in entities:
            key = self._entity_key(entity)
            if key is None or key in self._entities:
                continue
            if entity in superseded and not self._keep_superseded_entity(*key):
                continue
            self._entities[key] = entity

    def _keep_superseded_entity(self, platform: str, unique_id: str) -> bool:
        """Return whether a superseded entity is in use, and remove it if it is disabled.

        Args:
            platform: The entity platform, such as "sensor".
            unique_id: The unique ID of the entity.
        """
        registry = er.async_get(self.hass)
        entity_id = registry.async_get_entity_id(platform, DOMAIN, unique_id)
        entry = registry.async_get(entity_id) if entity_id is not None else None
        if entry is None:
            return False
        # Entities of a disabled device are disabled too, but come back with it
        if entry.disabled_by not in (
            er.RegistryEntryDisabler.INTEGRATION,
            er.RegistryEntryDisabler.USER,
        ):
            return True
        _LOGGER.debug("Removing superseded entity %s", entry.entity_id)
        registry.async_remove(entry.entity_id)
        return False

    def try_get_erd_value(self, code: ErdCodeType) -> Any:
        try:
            return self.appliance.get_erd_value(code)
        except Exception:
            return None

    def has_erd_code(self, code: ErdCodeType) -> bool:
        try:
            self.appliance.get_erd_value(code)
            return True
        except Exception:
            return False

    async def async_set_erd_value(self, erd_code: ErdCodeType, value: Any) -> None:
        """Send a new ERD value to the appliance, translating errors to HA exceptions."""
        if not self.available:
            raise HaCannotConnect(
                f"Cannot set {erd_code} on {self.entity_identifier}: appliance is unavailable"
            )
        try:
            await self.appliance.async_set_erd_value(erd_code, value)
        except (GeAuthFailedError, GeNotAuthenticatedError) as err:
            raise HaAuthError(
                f"Authentication failed setting {erd_code} on {self.entity_identifier}"
            ) from err
        except (GeGeneralServerError, aiohttp.ClientError, TimeoutError, OSError) as err:
            raise HaCannotConnect(
                f"Failed communicating with {self.entity_identifier} setting {erd_code}"
            ) from err
        except (ValueError, KeyError, TypeError) as err:
            raise ServiceValidationError(
                f"Invalid value {value!r} for {erd_code} on {self.entity_identifier}"
            ) from err
        except Exception as err:
            raise HomeAssistantError(
                f"Unexpected error setting {erd_code} on {self.entity_identifier}: {err}"
            ) from err

    def _infer_brand_from_model(self, model: str) -> ErdBrand | None:
        """
        Infer the appliance brand from model number using first-letter mapping
        and special prefix handling.
        """
        if not model:
            _LOGGER.debug("Model number is empty, cannot infer brand.")
            return None

        m = model.strip().upper()

        # Try special prefixes
        for prefix, brand_or_idx in BRAND_SPECIAL_PREFIXES.items():
            if m.startswith(prefix):
                if isinstance(brand_or_idx, ErdBrand):
                    _LOGGER.debug(f"Model '{m}': inferred brand '{brand_or_idx.name}' from prefix '{prefix}'")
                    return brand_or_idx

                idx = brand_or_idx
                if len(m) > idx:
                    brand_letter = m[idx]
                    brand = BRAND_FIRST_LETTER_MAP.get(brand_letter)
                    if brand:
                        _LOGGER.debug(f"Model '{m}': inferred brand '{brand.name}' from prefix '{prefix}' at position {idx + 1}")
                        return brand
                _LOGGER.debug(f"Model '{m}': prefix '{prefix}' found but brand letter at position {idx + 1} not recognized")
                return None

        # Try general
        first_letter = m[0]
        brand = BRAND_FIRST_LETTER_MAP.get(first_letter)
        if brand:
            _LOGGER.debug(f"Model '{m}': inferred brand '{brand.name}' from first letter '{first_letter}'")
            return brand

        # Log and return
        _LOGGER.debug(f"Model '{m}': could not infer brand (first letter '{first_letter}' not in mapping)")
        return None
