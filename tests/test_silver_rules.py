"""Offline unit tests for Silver PARALLEL_UPDATES and log-when-unavailable rules."""

import importlib
import logging
import unittest
from unittest.mock import MagicMock

from custom_components.ge_home.const import RETRY_OFFLINE_COUNT
from custom_components.ge_home.update_coordinator import GeHomeUpdateCoordinator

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


class TestLogWhenUnavailable(unittest.TestCase):
    """Ensure availability transitions log once on offline and once on restore."""

    def test_logs_once_on_unavailable_and_once_on_restore(self) -> None:
        coordinator = GeHomeUpdateCoordinator.__new__(GeHomeUpdateCoordinator)
        client = MagicMock()
        client.connected = False
        coordinator._client = client  # pyright: ignore[reportPrivateUsage]
        coordinator._retry_count = RETRY_OFFLINE_COUNT + 1  # pyright: ignore[reportPrivateUsage]
        coordinator._was_unavailable = False  # pyright: ignore[reportPrivateUsage]

        logger_name = "custom_components.ge_home.update_coordinator"
        with self.assertLogs(logger_name, level=logging.INFO) as logs:
            # First offline transition logs WARNING once
            coordinator._update_availability_logging()  # pyright: ignore[reportPrivateUsage]
            # Subsequent offline checks should not repeat the warning
            coordinator._update_availability_logging()  # pyright: ignore[reportPrivateUsage]
            # Restoring connection logs INFO once
            client.connected = True
            coordinator._update_availability_logging()  # pyright: ignore[reportPrivateUsage]
            coordinator._update_availability_logging()  # pyright: ignore[reportPrivateUsage]

        self.assertEqual(2, len(logs.records))
        self.assertEqual(logging.WARNING, logs.records[0].levelno)
        self.assertIn("unavailable", logs.records[0].getMessage().lower())
        self.assertEqual(logging.INFO, logs.records[1].levelno)
        self.assertIn("restored", logs.records[1].getMessage().lower())


if __name__ == "__main__":
    unittest.main()
