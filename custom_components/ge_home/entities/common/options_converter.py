from typing import Any


class OptionsConverter:
    @property
    def options(self) -> list[str]:
        return []
    def from_option_string(self, value: str) -> Any:
        return value
    def to_option_string(self, value: Any) -> str | None:
        return str(value)
