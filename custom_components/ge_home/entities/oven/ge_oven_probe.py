"""Oven probe target temperature entities."""

from gehomesdk import ErdCodeType, ErdDataType, OvenCookSetting
from homeassistant.components.number import NumberDeviceClass, NumberMode
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import ServiceValidationError
from propcache.api import cached_property

from ...protocols import ApplianceApiProtocol
from ..common import GeErdNumber, GeErdSensor


def _probe_setting(
    api: ApplianceApiProtocol, erd_code: ErdCodeType
) -> OvenCookSetting | None:
    """Return the current probe cooking settings, when populated."""
    setting = api.try_get_erd_value(erd_code)
    if (
        isinstance(setting, OvenCookSetting)
        and setting.cook_mode.probe
        and setting.probe_temperature > 0
    ):
        return setting
    return None


class GeOvenProbeTargetSensor(GeErdSensor):
    """Report the probe target embedded in the oven cook setting."""

    def __init__(
        self, api: ApplianceApiProtocol, erd_code: ErdCodeType, name: str
    ) -> None:
        super().__init__(
            api,
            erd_code,
            erd_override=name,
            icon_override="mdi:thermometer-check",
            device_class_override=SensorDeviceClass.TEMPERATURE,
            data_type_override=ErdDataType.INT,
            uom_override=UnitOfTemperature.FAHRENHEIT,
        )

    @cached_property
    def unique_id(self) -> str:
        """Keep the probe sensor distinct from the cook-mode sensor."""
        return f"{super().unique_id}_probe_target_temperature"

    @property
    def native_value(self) -> int | None:
        """Return the active probe target in Fahrenheit."""
        setting = _probe_setting(self.api, self.erd_code)
        return setting.probe_temperature if setting is not None else None


class GeOvenProbeTargetNumber(GeErdNumber):
    """Adjust the target during an existing probe cooking program."""

    def __init__(
        self,
        api: ApplianceApiProtocol,
        erd_code: ErdCodeType,
        remote_erd_code: ErdCodeType,
        name: str,
    ) -> None:
        super().__init__(
            api,
            erd_code,
            erd_override=name,
            icon_override="mdi:thermometer-check",
            device_class_override=NumberDeviceClass.TEMPERATURE,
            data_type_override=ErdDataType.INT,
            uom_override=UnitOfTemperature.FAHRENHEIT,
            # SmartHQ permits 100–200°F in 1°F increments for oven probes.
            min_value=100,
            max_value=200,
            step_value=1,
            mode=NumberMode.BOX,
        )
        self._remote_erd_code = remote_erd_code

    @cached_property
    def unique_id(self) -> str:
        """Keep the number distinct from the sensor in the appliance registry."""
        return f"{super().unique_id}_probe_target_temperature_number"

    @property
    def available(self) -> bool:
        """Allow edits only during a remotely enabled probe program."""
        return (
            super().available
            and self.api.try_get_erd_value(self._remote_erd_code) is True
            and _probe_setting(self.api, self.erd_code) is not None
        )

    @property
    def native_value(self) -> float | None:
        """Return the active probe target in Fahrenheit."""
        setting = _probe_setting(self.api, self.erd_code)
        return float(setting.probe_temperature) if setting is not None else None

    async def async_set_native_value(self, value: float) -> None:
        """Write a new probe target while preserving every other cook field."""
        if not self.native_min_value <= value <= self.native_max_value:
            raise ServiceValidationError("Probe target must be between 100°F and 200°F")

        setting = _probe_setting(self.api, self.erd_code)
        if setting is None or not self.available:
            raise ServiceValidationError(
                "Probe cooking must be active and remotely enabled"
            )

        await self._async_set_erd_value(
            self.control_erd_code, setting._replace(probe_temperature=round(value))
        )
