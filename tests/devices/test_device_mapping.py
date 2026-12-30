"""Offline unit tests for device API mapping and model quirks (#497)."""

import unittest
from unittest.mock import MagicMock

from gehomesdk import ErdApplianceType, ErdBrand, ErdCode, ErdCodeType
from homeassistant.components.sensor import SensorDeviceClass

from custom_components.ge_home.devices import (
    DishwasherApi,
    DualDishwasherApi,
    FridgeApi,
    WineChillerApi,
    get_appliance_api_type,
)
from custom_components.ge_home.entities import GeDishDrawerRunStateSensor


def _make_fp_dishwasher_api(model_number: str = "DDS196US") -> DishwasherApi:
    erd_values: dict[ErdCodeType, object] = {
        ErdCode.MODEL_NUMBER: model_number,
        ErdCode.SERIAL_NUMBER: "SN12345",
        ErdCode.BRAND: ErdBrand.FISHER_PAYKEL,
    }

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_value(code: ErdCodeType) -> object:
        return erd_values[code]

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_value.side_effect = _get_value

    coordinator = MagicMock()
    coordinator.online = True
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False
    return DishwasherApi(coordinator, appliance)


class TestDualDishwasherSingleDrawerQuirk(unittest.TestCase):
    """Tests for routing DDS* Single DishDrawers to DishwasherApi (#497)."""

    def test_dds_model_routes_dual_dishwasher_to_single_dishwasher_api(self) -> None:
        self.assertIs(
            DishwasherApi,
            get_appliance_api_type(
                ErdApplianceType.DUAL_DISH_WASHER, model_number="DDS196US"
            ),
        )
        self.assertIs(
            DishwasherApi,
            get_appliance_api_type(
                ErdApplianceType.DUAL_DISH_WASHER, model_number="dds196us"
            ),
        )

    def test_double_dishdrawer_and_unknown_model_stay_dual(self) -> None:
        self.assertIs(
            DualDishwasherApi,
            get_appliance_api_type(
                ErdApplianceType.DUAL_DISH_WASHER,
                model_number="DD24DTX6PX1",
                known_properties={
                    ErdCode.DISHWASHER_CYCLE_STATE,
                    ErdCode.DISHWASHER_UPPER_CYCLE_STATE,
                },
            ),
        )
        self.assertIs(
            DualDishwasherApi,
            get_appliance_api_type(ErdApplianceType.DUAL_DISH_WASHER),
        )

    def test_capability_routes_single_drawer_without_upper_erds(self) -> None:
        self.assertIs(
            DishwasherApi,
            get_appliance_api_type(
                ErdApplianceType.DUAL_DISH_WASHER,
                model_number="AATD",
                known_properties={
                    ErdCode.DISHWASHER_CYCLE_STATE,
                    ErdCode.DISHWASHER_USER_SETTING,
                },
            ),
        )

    def test_dual_dishwasher_retains_both_fp_run_state_sensors(self) -> None:
        api = _make_fp_dishwasher_api("DD24DTX6PX1")
        dual_api = DualDishwasherApi(api.coordinator, api.appliance)
        run_state_sensors = [
            e
            for e in dual_api.get_all_entities()
            if isinstance(e, GeDishDrawerRunStateSensor)
        ]
        self.assertEqual(2, len(run_state_sensors))

    def test_fp_single_dishwasher_uses_run_state_sensor(self) -> None:
        api = _make_fp_dishwasher_api("DDS196US")
        entities = api.get_all_entities()
        run_state_sensors = [
            e for e in entities if isinstance(e, GeDishDrawerRunStateSensor)
        ]
        self.assertEqual(1, len(run_state_sensors))
        self.assertEqual(SensorDeviceClass.ENUM, run_state_sensors[0].device_class)
        self.assertEqual(
            ["Idle", "Running", "Paused", "Cycle Ending"],
            run_state_sensors[0].options,
        )


class TestWineChillerMapping(unittest.TestCase):
    """Keep generic refrigerator support outside the confirmed layout."""

    def test_confirmed_model(self) -> None:
        """Normalize only casing and surrounding whitespace."""
        for model in ("CCR06DM2PBS5", "ccr06dm2pbs5", "  CCR06DM2PBS5  "):
            with self.subTest(model=model):
                self.assertIs(
                    get_appliance_api_type(ErdApplianceType.WINE_CHILLER, model),
                    WineChillerApi,
                )

    def test_other_appliance_types(self) -> None:
        """Require the wine chiller type even for an exact model match."""
        for kind in (ErdApplianceType.FRIDGE, ErdApplianceType.BEVERAGE_CENTER):
            with self.subTest(kind=kind):
                self.assertIs(get_appliance_api_type(kind, "CCR06DM2PBS5"), FridgeApi)

    def test_unknown_and_missing_models_use_generic_api(self) -> None:
        """Keep generic routing when the model cannot identify a known layout."""
        for model in ("TEST-UNKNOWN", None, "", "  ", "CCR06DM2PBS", "CCR06DM2PBS50"):
            with self.subTest(model=model):
                self.assertIs(
                    get_appliance_api_type(ErdApplianceType.WINE_CHILLER, model_number=model),
                    FridgeApi,
                )

    def test_wine_chiller_routes_to_fridge_api(self) -> None:
        self.assertIs(
            FridgeApi,
            get_appliance_api_type(
                ErdApplianceType.WINE_CHILLER, model_number="CCP06DP4PBW2"
            ),
        )


if __name__ == "__main__":
    unittest.main()
