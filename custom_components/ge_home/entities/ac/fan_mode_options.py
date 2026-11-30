import logging
from typing import Any

from gehomesdk import ErdAcFanSetting

from ..common import OptionsConverter

_LOGGER = logging.getLogger(__name__)

class AcFanModeOptionsConverter(OptionsConverter):
    def __init__(self, default_option: ErdAcFanSetting = ErdAcFanSetting.AUTO):
        self._default = default_option
       
    @property
    def options(self) -> list[str]:
        return [i.stringify() for i in [ErdAcFanSetting.AUTO, ErdAcFanSetting.LOW, ErdAcFanSetting.MED, ErdAcFanSetting.HIGH]]
 
    def from_option_string(self, value: str) -> Any:
        try:
            return ErdAcFanSetting[value.upper().replace(" ","_")]
        except Exception:
            _LOGGER.warning(f"Could not set fan mode to {value}")
            return self._default

    def to_option_string(self, value: Any) -> str | None:
        mapped = {
                ErdAcFanSetting.AUTO: ErdAcFanSetting.AUTO,
                ErdAcFanSetting.LOW: ErdAcFanSetting.LOW,
                ErdAcFanSetting.LOW_AUTO: ErdAcFanSetting.AUTO,
                ErdAcFanSetting.MED: ErdAcFanSetting.MED,
                ErdAcFanSetting.MED_AUTO: ErdAcFanSetting.AUTO,
                ErdAcFanSetting.HIGH: ErdAcFanSetting.HIGH,
                ErdAcFanSetting.HIGH_AUTO: ErdAcFanSetting.HIGH
            }.get(value)

        if(isinstance(mapped, ErdAcFanSetting)):
           return mapped.stringify()

        _LOGGER.warning(f"Could not determine fan mode mapping for {value}")
        return self._default.stringify()

class AcFanOnlyFanModeOptionsConverter(AcFanModeOptionsConverter):
    def __init__(self):
        super().__init__(ErdAcFanSetting.LOW)

    @property
    def options(self) -> list[str]:
        return [i.stringify() for i in [ErdAcFanSetting.LOW, ErdAcFanSetting.MED, ErdAcFanSetting.HIGH]]

    def to_option_string(self, value: Any) -> str | None:
        result = super().to_option_string(value)
        if result not in self.options:
            return self._default.stringify()
        return result
