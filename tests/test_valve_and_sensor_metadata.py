"""Unit tests for native valve platform and sensor/entity metadata polish."""

import asyncio
from collections.abc import Iterable
from datetime import timedelta
from typing import Any
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from gehomesdk import (
    ErdApplianceType,
    ErdCode,
    ErdCodeClass,
    ErdCodeType,
    ErdDataType,
    ErdWaterSoftenerShutoffValveState,
)
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.components.valve import ValveDeviceClass, ValveEntityFeature
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity

from custom_components.ge_home.devices.espresso_maker import EspressoMakerApi
from custom_components.ge_home.devices.water_filter import WaterFilterApi
from custom_components.ge_home.devices.water_softener import WaterSoftenerApi
from custom_components.ge_home.entities import (
    GeErdButton,
    GeErdFilterPositionSelect,
    GeErdPropertySensor,
    GeErdSensor,
    GeErdShutoffPositionSelect,
    GeWaterSoftenerValve,
)
from custom_components.ge_home.valve import async_setup_entry


def _make_appliance(
    appliance_type: ErdApplianceType,
    erd_values: dict[ErdCodeType, Any],
    code_class: ErdCodeClass = ErdCodeClass.GENERAL,
) -> MagicMock:
    appliance = MagicMock()
    appliance.mac_addr = "AABBCCDDEEFF"
    appliance.initialized = True
    appliance.available = True
    appliance.appliance_type = appliance_type
    appliance.known_properties = set(erd_values.keys())
    appliance.client.loop = None

    def _get_erd(code: ErdCodeType) -> Any:
        if code not in erd_values:
            raise KeyError(code)
        return erd_values[code]

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    appliance.get_erd_value.side_effect = _get_erd
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_code_class.return_value = code_class
    appliance.get_erd_code_data_type.return_value = ErdDataType.INT
    appliance.get_erd_code_options.return_value = None
    return appliance


def _make_coordinator() -> MagicMock:
    coordinator = MagicMock()
    coordinator.use_legacy_naming = False
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.online = True
    return coordinator


class TestWaterSoftenerValve(unittest.TestCase):
    """Tests for GeWaterSoftenerValve and valve platform setup."""

    def test_valve_state_and_commands(self) -> None:
        erd_values: dict[ErdCodeType, Any] = {
            ErdCode.SERIAL_NUMBER: "SER123",
            ErdCode.MODEL_NUMBER: "GXSH40V",
            ErdCode.WH_SOFTENER_SHUTOFF_VALVE_STATE: ErdWaterSoftenerShutoffValveState.OPEN,
            ErdCode.WH_SOFTENER_SHUTOFF_VALVE_CONTROL: ErdWaterSoftenerShutoffValveState.OPEN,
        }
        api = MagicMock()
        api.entity_identifier = "AABBCCDDEEFF"
        api.use_legacy_naming = False
        api.native_entity_name.side_effect = lambda name: name  # pyright: ignore[reportUnknownLambdaType]
        api.available = True
        api.appliance = _make_appliance(ErdApplianceType.WATER_SOFTENER, erd_values)
        api.try_get_erd_value.side_effect = erd_values.get
        api.async_set_erd_value = AsyncMock()

        valve = GeWaterSoftenerValve(api)
        self.assertEqual(valve.unique_id, "ge_home_AABBCCDDEEFF_shutoff_valve")
        self.assertEqual(valve.name, "Shutoff Valve")
        self.assertEqual(valve.device_class, ValveDeviceClass.WATER)
        self.assertEqual(
            valve.supported_features,
            ValveEntityFeature.OPEN | ValveEntityFeature.CLOSE,
        )
        self.assertIs(valve.is_closed, False)

        asyncio.run(valve.async_close_valve())
        api.async_set_erd_value.assert_awaited_with(
            ErdCode.WH_SOFTENER_SHUTOFF_VALVE_CONTROL,
            ErdWaterSoftenerShutoffValveState.CLOSED,
        )

        erd_values[ErdCode.WH_SOFTENER_SHUTOFF_VALVE_STATE] = (
            ErdWaterSoftenerShutoffValveState.CLOSED
        )
        self.assertIs(valve.is_closed, True)

        asyncio.run(valve.async_open_valve())
        api.async_set_erd_value.assert_awaited_with(
            ErdCode.WH_SOFTENER_SHUTOFF_VALVE_CONTROL,
            ErdWaterSoftenerShutoffValveState.OPEN,
        )

        erd_values[ErdCode.WH_SOFTENER_SHUTOFF_VALVE_STATE] = (
            ErdWaterSoftenerShutoffValveState.TRANSITION
        )
        self.assertIsNone(valve.is_closed)
        with self.assertRaises(HomeAssistantError):
            asyncio.run(valve.async_open_valve())
        with self.assertRaises(HomeAssistantError):
            asyncio.run(valve.async_close_valve())

    def test_water_softener_api_and_valve_platform_registration(self) -> None:
        erd_values: dict[ErdCodeType, Any] = {
            ErdCode.SERIAL_NUMBER: "SER123",
            ErdCode.MODEL_NUMBER: "GXSH40V",
            ErdCode.WH_SOFTENER_SHUTOFF_VALVE_STATE: ErdWaterSoftenerShutoffValveState.OPEN,
            ErdCode.WH_SOFTENER_SHUTOFF_VALVE_CONTROL: ErdWaterSoftenerShutoffValveState.OPEN,
        }
        coordinator = _make_coordinator()
        coordinator.initialized = True
        appliance = _make_appliance(ErdApplianceType.WATER_SOFTENER, erd_values)
        api = WaterSoftenerApi(coordinator, appliance)
        api.pin_entity_identifier("AABBCCDDEEFF")
        api.build_entities_list()
        coordinator.appliance_apis = {"AABBCCDDEEFF": api}

        valves = [e for e in api.entities if isinstance(e, GeWaterSoftenerValve)]
        legacy_selects = [
            e for e in api.entities if isinstance(e, GeErdShutoffPositionSelect)
        ]
        self.assertEqual(len(valves), 1)
        self.assertEqual(len(legacy_selects), 1)
        self.assertTrue(valves[0].entity_registry_enabled_default)
        self.assertFalse(legacy_selects[0].entity_registry_enabled_default)

        entry = MagicMock()
        entry.runtime_data = coordinator
        added: list[Entity] = []

        def _add_entities(
            new_entities: Iterable[Entity], update_before_add: bool = False
        ) -> None:
            del update_before_add
            added.extend(new_entities)

        registry = MagicMock()
        registry.async_is_registered.return_value = False
        with patch("custom_components.ge_home.valve.er.async_get", return_value=registry):
            asyncio.run(async_setup_entry(MagicMock(), entry, _add_entities))

        self.assertEqual(len(added), 1)
        self.assertIsInstance(added[0], GeWaterSoftenerValve)


class TestSensorAndEntityMetadata(unittest.TestCase):
    """Tests for Phase 5 sensor state_class, timespan property, and EntityCategory fixes."""

    def test_sensor_state_class_defaults(self) -> None:
        api = MagicMock()
        api.entity_identifier = "AABBCCDDEEFF"
        api.use_legacy_naming = False
        api.appliance = _make_appliance(
            ErdApplianceType.OVEN,
            {ErdCode.RESOURCE_CUMULATIVE_ENERGY: 100},
            code_class=ErdCodeClass.ENERGY,
        )
        energy_sensor = GeErdSensor(api, ErdCode.RESOURCE_CUMULATIVE_ENERGY)
        self.assertEqual(energy_sensor.device_class, SensorDeviceClass.ENERGY)
        # ENERGY must not default to MEASUREMENT (invalid in HA).
        self.assertIsNone(energy_sensor.state_class)

        api.appliance.get_erd_code_class.return_value = ErdCodeClass.BATTERY
        battery_sensor = GeErdSensor(api, ErdCode.RESOURCE_CUMULATIVE_ENERGY)
        self.assertEqual(battery_sensor.device_class, SensorDeviceClass.BATTERY)
        self.assertEqual(battery_sensor.state_class, SensorStateClass.MEASUREMENT)

    def test_property_sensor_timespan_conversion(self) -> None:
        api = MagicMock()
        api.entity_identifier = "AABBCCDDEEFF"
        api.use_legacy_naming = False
        api.appliance = _make_appliance(
            ErdApplianceType.FRIDGE,
            {ErdCode.HOT_WATER_STATUS: MagicMock(time_until_ready=timedelta(minutes=3))},
        )
        sensor = GeErdPropertySensor(
            api,
            ErdCode.HOT_WATER_STATUS,
            "time_until_ready",
            device_class_override=SensorDeviceClass.DURATION,
            uom_override=UnitOfTime.SECONDS,
            data_type_override=ErdDataType.TIMESPAN,
        )
        self.assertEqual(sensor.native_value, 180.0)
        self.assertEqual(sensor.device_class, SensorDeviceClass.DURATION)

    def test_control_entity_categories(self) -> None:
        espresso_appliance = _make_appliance(
            ErdApplianceType.ESPRESSO_MAKER,
            {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "C7CEBBS",
            },
        )
        espresso_api = EspressoMakerApi(_make_coordinator(), espresso_appliance)
        espresso_api.pin_entity_identifier("AABBCCDDEEFF")
        descale_buttons = [
            e
            for e in espresso_api.get_all_entities()
            if isinstance(e, GeErdButton)
            and e.erd_code in (ErdCode.CCM_START_DESCALING, ErdCode.CCM_CANCEL_DESCALING)
        ]
        self.assertEqual(len(descale_buttons), 2)
        for btn in descale_buttons:
            self.assertEqual(btn.entity_category, EntityCategory.CONFIG)

        wf_appliance = _make_appliance(
            ErdApplianceType.POE_WATER_FILTER,
            {
                ErdCode.SERIAL_NUMBER: "SER123",
                ErdCode.MODEL_NUMBER: "GXWH70M",
                ErdCode.WH_FILTER_POSITION: MagicMock(),
            },
        )
        wf_api = WaterFilterApi(_make_coordinator(), wf_appliance)
        wf_api.pin_entity_identifier("AABBCCDDEEFF")
        pos_select = next(
            e
            for e in wf_api.get_all_entities()
            if isinstance(e, GeErdFilterPositionSelect)
        )
        self.assertIsNone(pos_select.entity_category)


if __name__ == "__main__":
    unittest.main()
