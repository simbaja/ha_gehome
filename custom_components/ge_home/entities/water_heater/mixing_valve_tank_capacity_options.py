import logging
from typing import Any

from gehomesdk import ErdWaterHeaterMixingValveTankCapacity

from ..common import OptionsConverter

_LOGGER = logging.getLogger(__name__)


class MixingValveTankCapacityOptionsConverter(OptionsConverter):
    @property
    def options(self) -> list[str]:
        return [
            s
            for i in ErdWaterHeaterMixingValveTankCapacity
            if i != ErdWaterHeaterMixingValveTankCapacity.UNKNOWN
            if (s := i.stringify()) is not None
        ]

    def from_option_string(self, value: str) -> Any:
        try:
            return ErdWaterHeaterMixingValveTankCapacity[value.upper().replace("-", "_")]
        except Exception:
            _LOGGER.warning(f"Could not set mixing valve tank capacity to {value.upper()}")
            return ErdWaterHeaterMixingValveTankCapacity.NORMAL

    def to_option_string(self, value: ErdWaterHeaterMixingValveTankCapacity | None) -> str | None:
        try:
            if value is not None:
                return value.stringify()
        except Exception:
            pass
        return ErdWaterHeaterMixingValveTankCapacity.NORMAL.stringify()
