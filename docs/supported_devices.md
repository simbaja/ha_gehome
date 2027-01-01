# Supported Devices & Functions

`ha_gehome` maps **26 `ErdApplianceType` device types** from `gehomesdk` to Home Assistant entities. Availability of individual sensors and controls depends on the ERDs reported by your specific appliance model and firmware.

---

## Supported Appliance Types

| Category | Appliance Type | `ApplianceApi` | Key Functions & Entities |
| :--- | :--- | :--- | :--- |
| **Kitchen — Cooking** | Oven | `OvenApi` | Upper/lower cavity climate, cook modes, target/current temperature, kitchen timers, oven lights, Sabbath mode, panel settings (sound, end tone, clock format, control lock) |
| **Kitchen — Cooking** | Cooktop (Standard, Gas, Electric) | `CooktopApi` | Burner status binary sensors, power/flame level sensors, kitchen timers (`number` in minutes) |
| **Kitchen — Cooking** | Range Hood | `HoodApi` | Native `fan` (low/medium/high + boost preset) and `light` entities, plus legacy compatibility selects (disabled by default) |
| **Kitchen — Cooking** | Microwave | `MicrowaveApi` | Door/state sensors, timers, cook status |
| **Kitchen — Cooking** | Advantium | `AdvantiumApi` | Cook modes, timers, light/vent controls, built-in microwave ERD sensors |
| **Kitchen — Cooking** | Toaster Oven | `ToasterOvenApi` | Cook modes, temperatures, crisp finish, light control |
| **Kitchen — Refrigeration** | Fridge, Beverage Center & Wine Chiller (default) | `FridgeApi` | Fridge/freezer/convertible drawer temperatures & setpoints, setpoint limits, per-door binary sensors, ice maker & turbo cool switches, interior/proximity lights, water filter life (`%` & days), AutoFill pitcher & hydration station sensors, alert binary sensors, K-Cup switch |
| **Kitchen — Refrigeration** | [Café CCR06DM2PBS5 and CCP06DP4PBW2](#dual-zone-wine-center) | `WineChillerApi` | Independent upper and lower zone controls, setpoints and limits, single-door status, lighting and appliance modes |
| **Kitchen — Dishwashing** | Dishwasher | `DishwasherApi` | Cycle state/name, remaining time, delay start, leak detection, door status, pods remaining (`number`), reminders |
| **Kitchen — Dishwashing** | Dual Dishwasher (F&P) | `DualDishwasherApi` | Per-drawer (upper/lower) run state, user settings, and error state sensors |
| **Kitchen — Beverage & Ice** | Café Coffee Maker | `CcmApi` | Brew/grind-and-brew cups, strength, temperature, descale remaining cycles |
| **Kitchen — Beverage & Ice** | Espresso Maker | `EspressoMakerApi` | Brewing/emptying status, problem sensors, last brew details, water hardness, standby/steam/rinse, per-drink parameters |
| **Kitchen — Beverage & Ice** | Opal Ice Maker | `OimApi` | Ice making status, light level, descaling/filter sensors |
| **Kitchen — Beverage & Ice** | Under-Counter Ice Maker | `UcimApi` | Ice maker state, bin/filter sensors, controls |
| **Laundry** | Washer | `WasherApi` | Machine state, cycle name, remaining time, remote start/cycle button, Smart Dispense dosage select |
| **Laundry** | Dryer | `DryerApi` | Machine state, cycle name, remaining time, remote start/cycle button, Wrinkle Care button |
| **Laundry** | Combination Washer/Dryer | `WasherDryerApi` | Combined washer/dryer cycle state, controls, and cycle buttons |
| **Water** | Whole Home Water Filter | `WaterFilterApi` | Flow rate, filter life/usage sensors, Return to Remote Mode button |
| **Water** | Whole Home Water Softener | `WaterSoftenerApi` | Salt/water usage, shutoff valve position, regeneration status |
| **Water** | Whole Home Water Heater | `WaterHeaterApi` | Water heater `water_heater` entity, modes (including Haier variants), mixing valve capacity, anode rod, hot water remaining, time-to-temperature, T1/T2/T6/groundwater temperatures |
| **Climate / HVAC** | Window A/C | `WacApi` | `climate` entity (cool, heat, dry, auto, fan modes), quiet/turbo controls |
| **Climate / HVAC** | Split A/C | `SacApi` | `climate` entity, eco/quiet/turbo modes, self-clean controls and sensors |
| **Climate / HVAC** | Portable A/C | `PacApi` | `climate` entity (cool, dry, fan modes), temperature/fan controls |
| **Climate / HVAC** | Built-In A/C | `BiacApi` | `climate` entity, mode and fan controls |
| **Climate / HVAC** | Dehumidifier | `DehumidifierApi` | `humidifier` entity, fan speed options, tank/filter binary sensors |

---

## Dual-zone wine center

The **Café CCR06DM2PBS5** and **Café CCP06DP4PBW2** share a single door and two zones. The integration maps Fridge to Upper Zone and Freezer to Lower Zone. Other wine chillers retain the generic `FridgeApi` support introduced by [PR #603](https://github.com/simbaja/ha_gehome/pull/603). Refrigerators and beverage centers continue to use their existing mapping.

The CCR06DM2PBS5 exposed **15 entities** during hardware testing. For the CCP06DP4PBW2, the owner confirmed the zone mapping, 5.0–16.1 °C limits and single-door behavior under the generic mapping. Hardware testing of the specialized mapping on that model is pending.

* **Upper Zone and Lower Zone** retain the `water_heater` platform for compatibility. Each zone has a separate setpoint sensor and minimum and maximum temperature diagnostics. Both zones reported 41–61°F. Controls use the reported limits when available and fall back to 41–61°F when limits are missing. The diagnostics show only reported limits. The appliance did not report measured temperatures, so current temperatures remain unknown.
* **Door** (binary sensor) and **Door Status** (Open or Closed) both report the single physical door.
* **Interior Light** sets brightness and controls how the light responds when the door opens. **Display Mode** controls illumination with the door closed. Interior Light can show `on` even when the LEDs are dark.
* **Lockout Mode**, **Sabbath Mode** and the **Model Info** diagnostic apply to the whole appliance.

**Adjust one zone at a time.** The appliance receives both targets together. Home Assistant waits for the SDK to report the updated pair before sending the next adjustment. If synchronization fails, queued adjustments are discarded. Check both targets in SmartHQ before retrying. The integration requests a fresh snapshot on the next attempt.

When upgrading from generic support, all 15 retained entities keep their unique IDs, including the `fridge` and `freezer` suffixes for Upper Zone and Lower Zone respectively. The four individual compartment door sensors (left, right, freezer and drawer) are omitted. Old registry entries may remain. Update any automations that used those sensors to use **Door**.

---

## Cross-Appliance Entities

Where supported by the appliance firmware, `ApplianceApi.get_base_entities()` also exposes common entities across all appliance types:

* **Clock & Sabbath:** `CLOCK_TIME` (diagnostic), `SABBATH_MODE` switch
* **Resource Monitoring (Diagnostic):**
  * Instantaneous power (`W`)
  * Cumulative energy (`Wh`), cold/hot water (`L` and `mL`), gas (`ft³`)
  * Demand response state & gas type
