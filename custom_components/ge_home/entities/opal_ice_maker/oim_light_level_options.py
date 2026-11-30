import logging
from typing import Any

from gehomesdk import ErdOimLightLevel

from ..common import OptionsConverter

_LOGGER = logging.getLogger(__name__)

class OimLightLevelOptionsConverter(OptionsConverter):
    @property
    def options(self) -> list[str]:
        return [i.stringify() for i in ErdOimLightLevel]
    def from_option_string(self, value: str) -> Any:
        try:
            return ErdOimLightLevel[value.upper()]
        except Exception:
            _LOGGER.warning(f"Could not set hood light level to {value.upper()}")
            return ErdOimLightLevel.OFF
    def to_option_string(self, value: ErdOimLightLevel | None) -> str | None:
        try:
            if value is not None:
                return value.stringify()
        except Exception:
            pass
        return ErdOimLightLevel.OFF.stringify()
