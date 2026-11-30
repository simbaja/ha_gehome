"""Offline unit tests for GE Home entity platform entry points."""

import importlib
import unittest

PLATFORM_MODULES = (
    "binary_sensor",
    "button",
    "climate",
    "fan",
    "humidifier",
    "light",
    "number",
    "select",
    "sensor",
    "switch",
    "water_heater",
)


class TestParallelUpdates(unittest.TestCase):
    """Ensure every platform defines PARALLEL_UPDATES = 0 for push updates."""

    def test_all_platforms_define_parallel_updates_zero(self) -> None:
        for platform_name in PLATFORM_MODULES:
            module = importlib.import_module(
                f"custom_components.ge_home.{platform_name}"
            )
            self.assertEqual(
                0,
                getattr(module, "PARALLEL_UPDATES", None),
                f"{platform_name} should define PARALLEL_UPDATES = 0",
            )


if __name__ == "__main__":
    unittest.main()
