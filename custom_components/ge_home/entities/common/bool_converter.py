from typing import Any

from gehomesdk import ErdOnOff


class BoolConverter:
    def boolify(self, value: Any) -> bool:
        return bool(value)
    def true_value(self) -> Any:
        return True
    def false_value(self) -> Any:
        return False

class ErdOnOffBoolConverter(BoolConverter):
    def boolify(self, value: ErdOnOff) -> bool:
        return value.boolify() or False
    def true_value(self) -> ErdOnOff:
        return ErdOnOff.ON
    def false_value(self) -> ErdOnOff:
        return ErdOnOff.OFF


class InvertedBoolConverter(BoolConverter):
    """BoolConverter that inverts the underlying boolean ERD value."""

    def boolify(self, value: Any) -> bool:
        return not bool(value)

    def true_value(self) -> Any:
        return False

    def false_value(self) -> Any:
        return True