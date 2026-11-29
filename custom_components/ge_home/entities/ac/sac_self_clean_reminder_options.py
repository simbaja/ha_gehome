import logging
from typing import Any, List, Optional

from gehomesdk.erd.values.ac import ErdSacSelfCleanReminderDuration

from ..common import OptionsConverter

_LOGGER = logging.getLogger(__name__)


class SacSelfCleanReminderOptionsConverter(OptionsConverter):
    @property
    def options(self) -> List[str]:
        return [
            i.stringify()
            for i in ErdSacSelfCleanReminderDuration
            if i != ErdSacSelfCleanReminderDuration.UNKNOWN
        ]

    def from_option_string(self, value: str) -> Any:
        try:
            return ErdSacSelfCleanReminderDuration[value.upper().replace(" ", "_")]
        except KeyError:
            _LOGGER.warning("Could not set self-clean reminder duration to %s", value)
            return ErdSacSelfCleanReminderDuration.HOURS_500

    def to_option_string(self, value: ErdSacSelfCleanReminderDuration) -> Optional[str]:
        if value == ErdSacSelfCleanReminderDuration.UNKNOWN:
            return None
        return value.stringify()
