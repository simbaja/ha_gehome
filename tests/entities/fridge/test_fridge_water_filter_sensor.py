"""Offline unit tests for fridge water filter sensors (#555, #590)."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import (
    ErdCode,
    ErdCodeType,
    ErdEncoder,
    ErdFilterStatus,
    FridgeWaterFilterStatus,
)
from gehomesdk.erd.converters.fridge.fridge_water_filter_status_converter import (
    FridgeWaterFilterStatusConverter,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)

from custom_components.ge_home.devices.fridge import FridgeApi
from custom_components.ge_home.entities.fridge import (
    GeFridgeWaterFilterPropertySensor,
    GeFridgeWaterFilterStatusSensor,
)


def _make_fridge_api(
    water_filter: FridgeWaterFilterStatus | ErdFilterStatus | None = None,
) -> FridgeApi:
    encoder = ErdEncoder()
    values: dict[ErdCodeType, object] = {}
    if water_filter is not None:
        values[ErdCode.WATER_FILTER_STATUS] = water_filter

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_value(code: ErdCodeType) -> object:
        return values[code]

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "02:00:00:AA:BB:CC"
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_code_class.side_effect = encoder.get_code_class
    appliance.get_erd_code_data_type.side_effect = encoder.get_data_type
    appliance.get_erd_code_options.side_effect = encoder.get_erd_code_options
    appliance.get_erd_value.side_effect = _get_value
    appliance.stringify_erd_value.side_effect = encoder.stringify_value

    coordinator = MagicMock()
    coordinator.online = True
    coordinator.hass.config.units.temperature_unit = UnitOfTemperature.FAHRENHEIT
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False
    return FridgeApi(coordinator, appliance)


def _make_remaining_life_sensors(
    api: FridgeApi,
) -> tuple[GeFridgeWaterFilterPropertySensor, GeFridgeWaterFilterPropertySensor]:
    percent_sensor = GeFridgeWaterFilterPropertySensor(
        api,
        ErdCode.WATER_FILTER_STATUS,
        "percent_remaining",
        uom_override=PERCENTAGE,
    )
    days_sensor = GeFridgeWaterFilterPropertySensor(
        api,
        ErdCode.WATER_FILTER_STATUS,
        "days_remaining",
        uom_override=UnitOfTime.DAYS,
    )
    return percent_sensor, days_sensor


class TestGeFridgeWaterFilterSensors(unittest.TestCase):
    """Tests for fridge water filter status and remaining-life sensors."""

    def test_good_status_with_sentinel_placeholders(self) -> None:
        """Issue #590: Good status with 255/65535 must stay Good with unknown life."""
        water_filter = FridgeWaterFilterStatus(
            status=ErdFilterStatus.GOOD,
            percent_remaining=255,
            days_remaining=65535,
            days_since_expired=65535,
            dispenses_since_expired=65535,
        )
        api = _make_fridge_api(water_filter)
        status_sensor = GeFridgeWaterFilterStatusSensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            entity_category=EntityCategory.DIAGNOSTIC,
        )
        percent_sensor = GeFridgeWaterFilterPropertySensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            "percent_remaining",
            uom_override=PERCENTAGE,
        )
        days_sensor = GeFridgeWaterFilterPropertySensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            "days_remaining",
            uom_override=UnitOfTime.DAYS,
        )

        self.assertEqual("Good", status_sensor.native_value)
        self.assertIsNone(percent_sensor.native_value)
        self.assertIsNone(days_sensor.native_value)

    def test_expired_status_with_sentinel_placeholders(self) -> None:
        """Issue #555: Expired status with 255/65535 reports Expired and 0."""
        water_filter = FridgeWaterFilterStatus(
            status=ErdFilterStatus.EXPIRED,
            percent_remaining=255,
            days_remaining=65535,
            days_since_expired=10,
            dispenses_since_expired=50,
        )
        api = _make_fridge_api(water_filter)
        status_sensor = GeFridgeWaterFilterStatusSensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            entity_category=EntityCategory.DIAGNOSTIC,
        )
        percent_sensor = GeFridgeWaterFilterPropertySensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            "percent_remaining",
            uom_override=PERCENTAGE,
        )
        days_sensor = GeFridgeWaterFilterPropertySensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            "days_remaining",
            uom_override=UnitOfTime.DAYS,
        )

        self.assertEqual("Expired", status_sensor.native_value)
        self.assertEqual(0, percent_sensor.native_value)
        self.assertEqual(0, days_sensor.native_value)

    def test_replace_status_with_sentinel_returns_none(self) -> None:
        """Non-expired statuses with sentinel values report unknown remaining life."""
        water_filter = FridgeWaterFilterStatus(
            status=ErdFilterStatus.REPLACE,
            percent_remaining=255,
            days_remaining=65535,
            days_since_expired=65535,
            dispenses_since_expired=65535,
        )
        api = _make_fridge_api(water_filter)
        status_sensor = GeFridgeWaterFilterStatusSensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            entity_category=EntityCategory.DIAGNOSTIC,
        )
        percent_sensor = GeFridgeWaterFilterPropertySensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            "percent_remaining",
            uom_override=PERCENTAGE,
        )
        days_sensor = GeFridgeWaterFilterPropertySensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            "days_remaining",
            uom_override=UnitOfTime.DAYS,
        )

        self.assertEqual("Replace", status_sensor.native_value)
        self.assertIsNone(percent_sensor.native_value)
        self.assertIsNone(days_sensor.native_value)

    def test_good_status_with_valid_remaining_life(self) -> None:
        """Normal non-sentinel values pass through unchanged."""
        water_filter = FridgeWaterFilterStatus(
            status=ErdFilterStatus.GOOD,
            percent_remaining=72,
            days_remaining=120,
            days_since_expired=0,
            dispenses_since_expired=0,
        )
        api = _make_fridge_api(water_filter)
        status_sensor = GeFridgeWaterFilterStatusSensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            entity_category=EntityCategory.DIAGNOSTIC,
        )
        percent_sensor = GeFridgeWaterFilterPropertySensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            "percent_remaining",
            uom_override=PERCENTAGE,
        )
        days_sensor = GeFridgeWaterFilterPropertySensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            "days_remaining",
            uom_override=UnitOfTime.DAYS,
        )

        self.assertEqual("Good", status_sensor.native_value)
        self.assertEqual(72, percent_sensor.native_value)
        self.assertEqual(120, days_sensor.native_value)

    def test_good_status_with_zero_filled_payload(self) -> None:
        """Fridges that only send the status bytes report unknown life, not 0."""
        water_filter = FridgeWaterFilterStatusConverter().erd_decode(
            "000000000000000000"
        )
        api = _make_fridge_api(water_filter)
        status_sensor = GeFridgeWaterFilterStatusSensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            entity_category=EntityCategory.DIAGNOSTIC,
        )
        percent_sensor, days_sensor = _make_remaining_life_sensors(api)

        self.assertEqual("Good", status_sensor.native_value)
        self.assertIsNone(percent_sensor.native_value)
        self.assertIsNone(days_sensor.native_value)

    def test_replace_status_with_zero_filled_payload(self) -> None:
        """A zero-filled payload is unknown for every non-expired status."""
        water_filter = FridgeWaterFilterStatusConverter().erd_decode(
            "000100000000000000"
        )
        api = _make_fridge_api(water_filter)
        percent_sensor, days_sensor = _make_remaining_life_sensors(api)

        self.assertEqual(ErdFilterStatus.REPLACE, water_filter.status)
        self.assertIsNone(percent_sensor.native_value)
        self.assertIsNone(days_sensor.native_value)

    def test_expired_status_with_zero_filled_payload(self) -> None:
        """An expired filter with zeroed remaining life still reports 0."""
        water_filter = FridgeWaterFilterStatusConverter().erd_decode(
            "000200000000000000"
        )
        api = _make_fridge_api(water_filter)
        status_sensor = GeFridgeWaterFilterStatusSensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            entity_category=EntityCategory.DIAGNOSTIC,
        )
        percent_sensor, days_sensor = _make_remaining_life_sensors(api)

        self.assertEqual("Expired", status_sensor.native_value)
        self.assertEqual(0, percent_sensor.native_value)
        self.assertEqual(0, days_sensor.native_value)

    def test_good_status_with_one_zero_value_passes_through(self) -> None:
        """A single zero next to real data is a genuine reading."""
        water_filter = FridgeWaterFilterStatus(
            status=ErdFilterStatus.GOOD,
            percent_remaining=0,
            days_remaining=3,
            days_since_expired=0,
            dispenses_since_expired=0,
        )
        api = _make_fridge_api(water_filter)
        percent_sensor, days_sensor = _make_remaining_life_sensors(api)

        self.assertEqual(0, percent_sensor.native_value)
        self.assertEqual(3, days_sensor.native_value)

    def test_simple_enum_status_value(self) -> None:
        """Older fridges reporting plain ErdFilterStatus continue to work."""
        api = _make_fridge_api(ErdFilterStatus.GOOD)
        status_sensor = GeFridgeWaterFilterStatusSensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            entity_category=EntityCategory.DIAGNOSTIC,
        )
        self.assertEqual("Good", status_sensor.native_value)

    def test_missing_erd_value_returns_none(self) -> None:
        """Missing WATER_FILTER_STATUS yields None across all sensors."""
        api = _make_fridge_api(None)
        status_sensor = GeFridgeWaterFilterStatusSensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            entity_category=EntityCategory.DIAGNOSTIC,
        )
        percent_sensor = GeFridgeWaterFilterPropertySensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            "percent_remaining",
            uom_override=PERCENTAGE,
        )
        days_sensor = GeFridgeWaterFilterPropertySensor(
            api,
            ErdCode.WATER_FILTER_STATUS,
            "days_remaining",
            uom_override=UnitOfTime.DAYS,
        )

        self.assertIsNone(status_sensor.native_value)
        self.assertIsNone(percent_sensor.native_value)
        self.assertIsNone(days_sensor.native_value)


if __name__ == "__main__":
    unittest.main()
