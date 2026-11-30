from gehomesdk import ErdAcFanSetting, ErdCodeType, ErdDataType
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory

from ...protocols import ApplianceApiProtocol
from ..common import GeErdSensor
from .dehumidifier_fan_options import DehumidifierFanSettingOptionsConverter


class GeDehumidifierFanSpeedSensor(GeErdSensor):
    def __init__(
        self, 
        api: ApplianceApiProtocol, 
        erd_code: ErdCodeType, 
        erd_override: str | None = None, 
        icon_override: str | None = None, 
        device_class_override: SensorDeviceClass | None = None,
        state_class_override: SensorStateClass | None = None,
        uom_override: str | None = None,
        data_type_override: ErdDataType | None = None
    ):
    
        super().__init__(
            api, 
            erd_code, 
            erd_override, 
            icon_override, 
            device_class_override,
            state_class_override,
            uom_override,
            data_type_override,
            entity_category=EntityCategory.DIAGNOSTIC
        )

        self._converter = DehumidifierFanSettingOptionsConverter()

    @property
    def native_value(self) -> str | None:
        try:
            value: ErdAcFanSetting = self.appliance.get_erd_value(self.erd_code)
            return self._converter.to_option_string(value)
        except KeyError:
            return None

