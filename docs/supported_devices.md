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
| **Kitchen — Refrigeration** | Fridge & Beverage Center | `FridgeApi` | Fridge/freezer/convertible drawer temperatures & setpoints, setpoint limits, per-door and combined door binary sensors, ice maker & turbo cool switches, interior/proximity lights, water filter life (`%` & days), AutoFill pitcher & hydration station sensors, alert binary sensors, hot water `water_heater` entity with presets, K-Cup switch. The freezer, ice maker, and water dispenser are child devices of the refrigerator |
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

## Cross-Appliance Entities

Where supported by the appliance firmware, `ApplianceApi.get_base_entities()` also exposes common entities across all appliance types:

* **Clock & Sabbath:** `CLOCK_TIME` (diagnostic), `SABBATH_MODE` switch
* **Resource Monitoring (Diagnostic):**
  * Instantaneous power (`W`)
  * Cumulative energy (`Wh`), cold/hot water (`L` and `mL`), gas (`ft³`)
  * Demand response state & gas type
