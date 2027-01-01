# GE Home Appliances (SmartHQ)

Home Assistant custom integration (`cloud_push`) for GE WiFi-enabled (SmartHQ) appliances, built on `gehomesdk`.

## Supported Appliances

* **Kitchen:** Oven, Cooktop (Standard, Gas, Electric), Range Hood, Microwave, Advantium, Toaster Oven
* **Refrigeration:** Fridge, Beverage Center, Wine Chiller (including dual-zone controls for Café CCR06DM2PBS5 and CCP06DP4PBW2)
* **Dishwashing:** Dishwasher, Dual Dishwasher (F&P)
* **Beverage & Ice:** Café Coffee Maker, Espresso Maker, Opal Ice Maker, Under-Counter Ice Maker
* **Laundry:** Washer, Dryer, Combination Washer/Dryer
* **Water:** Whole Home Water Filter, Whole Home Water Softener, Whole Home Water Heater
* **Climate / HVAC:** A/C (Window, Split, Portable, Built-In), Dehumidifier

## Documentation

* [Full README](https://github.com/simbaja/ha_gehome/blob/master/README.md)
* [Supported Devices & Functions](https://github.com/simbaja/ha_gehome/blob/master/docs/supported_devices.md)
* [Configuration, Options & Removal](https://github.com/simbaja/ha_gehome/blob/master/docs/configuration.md)
* [Actions (Services) & Examples](https://github.com/simbaja/ha_gehome/blob/master/docs/actions_and_examples.md)
* [Data Updates, Limitations & Troubleshooting](https://github.com/simbaja/ha_gehome/blob/master/docs/troubleshooting.md)

**Forked from Andrew Mark's [repository](https://github.com/ajmarks/ha_components).**

> **Official GE Integration Note:** GE has started building an official SmartHQ integration at [geappliances/geappliances-smarthq-integration](https://github.com/geappliances/geappliances-smarthq-integration) using the newer Digital Twin API. You may want to evaluate it if it meets your needs.

{% if installed %}

### Changes as compared to your installed version

#### Breaking Changes

{% if version_installed.split('.') | map('int') < '2025.11.0'.split('.') | map('int') %}

* changed name of some SAC/WAC entities to have a AC prefix

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.2.0'.split('.') | map('int') %}

* Changed dishwasher pods to number
* Removed outdated laundry status sensor

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.15'.split('.') | map('int') %}

* Some enums changed names/values and may need updates to client code

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.6'.split('.') | map('int') %}

* Requires HA version 2022.12.0 or later

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.0'.split('.') | map('int') %}

* Requires HA version 2021.12.0 or later
* Enabled authentication to both US and EU regions (may require re-auth)
* Changed the sensors to use native value/uom
* Changed the temperatures to always be natively fahrenheit (API appears to always use this system) (@vignatyuk)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.4.0'.split('.') | map('int') %}

* Laundry support changes will cause entity names to be different, you will need to fix in HA (uninstall, reboot, delete leftover entitites, install, reboot)

{% endif %}

#### Changes

{% if version_installed.split('.') | map('int') < '2026.12.1'.split('.') | map('int') %}

* Added microwave rated power diagnostic sensor (`0x5C12`, `MICROWAVE_POWER_WATTS`) for Advantium-ERD microwaves
* Fixed fridge water filter status and remaining-life sensors so `255`/`65535` placeholder values only map to `0` when the filter is reported as `Expired` (non-expired filters keep their reported status and show `unknown` for placeholder remaining-life values) [#590]
* Updated `gehomesdk` (`2026.12.1`) to fix extended cooktop status (`0x5522`) decoding and add `centerRightFront`/`centerRightRear` slots and `BurnerStyle` support [#588]
* Fixed Café coffee maker regressions (`GeCcmCachedValue` load crash and missing drip coffee maker command buttons) [#591] and CCM number entities raising `NotImplementedError` on set
* Kept entity `unique_id` values stable when an appliance's serial comes and goes by storing the resolved identifier in the config entry [#593]
* Made set/`frozenset`-valued compound sensor attributes JSON-serializable for Home Assistant state writes

{% endif %}

{% if version_installed.split('.') | map('int') < '2026.12.0'.split('.') | map('int') %}

* Migrated climate and water heater entities to `native_*` temperature properties and removed deprecated `CONNECTION_CLASS` from config flow (#576)
* Added `protocols` layer, Ruff/Pyrefly/strict Pyright checks, and expanded offline unit tests
* Added Silver/Gold quality-scale improvements (`PARALLEL_UPDATES`, single-shot offline/recovery logging, `HomeAssistantError`/`ServiceValidationError` action handling, validated `DeviceInfo` serials, and disabled-by-default metadata/legacy oven light selects)
* Fixed MFA config and re-auth flows (isolated login cookies, re-auth form handling) [#561] (#574)
* Fixed `_async_remove_stale_devices` performance and `device_registry.devices` deprecation [#568, #558] (#579)
* Fixed oven Warm mode to send 170°F (#562) and reversed oven control lock via `gehomesdk` [#552]
* Fixed fridge water filter status, model info, expired filter sentinel values, and hydration station device class [#553, #555, #556] (#554)
* Fixed swapped-byte AC target temperature (`0x7003`) and transient refresh token loss via `gehomesdk` [#570]
* Added laundry delay start number entity [#334] and exposed `ENUM` device class/options on enum-backed sensors [#541]
* Routed Fisher & Paykel single DishDrawers (`DDS*`) to `DishwasherApi` [#497]
* Fixed dynamic climate `fan_modes` on `FAN_ONLY` transitions [#384] and `TIMESPAN` UOM/device class on water heater max-time sensors [#437]
* Fixed dehumidifier fan speed enum sensor (`ac_fan_setting`) `options` for `"Smart Dry"` [#584] and inverted oven Control Lock switch (`USER_INTERFACE_LOCKED`) [#552]

{% endif %}

{% if version_installed.split('.') | map('int') < '2026.8.0'.split('.') | map('int') %}

* Fixed fridge interior light entity disappearing when light is turned off (0 brightness) at startup [#545]
* Fixed turbo cool switch mapping on refrigerators

{% endif %}

{% if version_installed.split('.') | map('int') < '2026.6.0'.split('.') | map('int') %}

* Refactored common cooktop logic to apply to both cooktop and oven devices
* Tightened typing for binary sensor and sensor device/state classes
* Improved login error messages now specifically indicate when MFA or Terms of Service acceptance is required
* Removed AC-specific demand response sensors from WAC/BIAC (now provided by the cross-appliance resource sensors)

{% endif %}

{% if version_installed.split('.') | map('int') < '2026.2.0'.split('.') | map('int') %}

* Changed mode names for Haier water heaters [#442]
* Made LAUNDRY_MACHINE_STATE diagnostic on all appliances [#447]

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.11.0'.split('.') | map('int') %}

* Refactored code internally to improve reliability
* Cleaned up initialization and config flow

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.7.0'.split('.') | map('int') %}

* Silenced string prep warning [#386] (@derekcentrico)

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.5.0'.split('.') | map('int') %}

* Improved documentation around terms of acceptance

{% endif %}

{% if version_installed.split('.') | map('int') < '0.5.0'.split('.') | map('int') %}

* Added logic to prevent multiple configurations of the same GE account

{% endif %}

#### Features

{% if version_installed.split('.') | map('int') < '2026.12.0'.split('.') | map('int') %}

* Added configurable native Home Assistant entity naming (`has_entity_name`) via `use_legacy_naming` option [#452]
* Added Home Assistant diagnostics (config-entry and device) with secret/token/identifier redaction, `reconfigure` flow, and repair issues for auth/terms errors
* Expanded espresso maker support (brewing/emptying status, problem sensors, last brew details, water hardness, standby/steam durations, and per-drink parameters) [#438] (#565)
* Added Café Speciality Grind and Brew coffee maker support and descale remaining cycles sensor [#251, #445, #547] (#572)
* Added independent oven light entities and preferred oven cooking mode ordering (#564)
* Added water heater mixing valve capacity, anode rod, hot water remaining, time-to-temperature, and T1/T2/T6/groundwater temperature sensors [#437] (#560)
* Added Advantium ERD sensors for built-in microwaves (e.g., PWB7030) (#578)
* Added Dryer Wrinkle Care button [#563] (#569), Washer Smart Dispense dosage select (#581), and POE water filter Return to Remote Mode button (#573)
* Added Split AC self-clean controls and sensors [#548, #470], dishwasher leak detection [#535], and dual dishwasher error/DishDrawer run state sensors (#575)

{% endif %}

{% if version_installed.split('.') | map('int') < '2026.8.0'.split('.') | map('int') %}

* Added per-door binary sensors for refrigerators (left/right, freezer, drawer, and Fridge V2 doors)
* Added setpoint and setpoint limit sensors for refrigerators
* Added water filter remaining life (%) and days remaining sensors
* Added AutoFill pitcher state/presence/full and hydration station water consumption entities
* Added alert notification binary sensors for refrigerator alert conditions
* Added cavity diagnostic sensors and panel setting controls (sound level, end tone, clock format, control lock) for ovens
* Added additional cross-appliance resource usage sensors (energy in Wh, water in mL, gas type)

{% endif %}

{% if version_installed.split('.') | map('int') < '2026.7.0'.split('.') | map('int') %}

* Added support for toaster oven appliances and toaster oven light control
* Added ability to change between mac/serial for unique id generation
* Improved handling of auto mode for some WACs [#536]

{% endif %}

{% if version_installed.split('.') | map('int') < '2026.6.0'.split('.') | map('int') %}

* Added hood fan and light entities [#507]
* Added cooktop-specific entities (sensors and controls)
* Added kitchen timer to cooktop as number entities (in minutes)
* Added gas cooktop to known device mapping
* Added quiet/turbo mode for AC-capable appliances [#397]
* Added potential support for dishwasher delay start on some models [#434]
* Added cross-appliance resource usage sensors to all supported appliances (instantaneous power, cumulative energy, hot/cold water, gas usage) where the appliance reports them [#335,#492]

{% endif %}

{% if version_installed.split('.') | map('int') < '2026.2.0'.split('.') | map('int') %}

* Added DRY mode to HVAC options and mappings [#441]
* Added GeWasherCycleButton to WasherDryerApi [#462]
* Added DishDrawer User Setting wifi_enabled (read only) [#463]

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.12.0'.split('.') | map('int') %}

* Changed time-related entities to be durations instead of text [#312]

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.11.0'.split('.') | map('int') %}

* Added heat mode for Window ACs
* Added support for Advantium
* Brand inference and stale device cleanup
* Added support for new hoods that require state/control ERDs
* Added entity categorization
* Added dishwasher remote commands

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.7.0'.split('.') | map('int') %}

* Enabled Washer/Dryer remote start [#369] (@derekcentrico)
* Enabled K-cup refrigerator functionality [#101] (@derekcentrico)

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.5.0'.split('.') | map('int') %}

* Added boost/active states for water heaters

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.2.0'.split('.') | map('int') %}

* Added under counter ice maker controls and sensors
* Changed versioning scheme for integration

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.15'.split('.') | map('int') %}

* Improved Support for Laundry

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.9'.split('.') | map('int') %}

* Added additional fridge controls (#200)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.8'.split('.') | map('int') %}

* Added Dehumidifier (#114)
* Added oven drawer sensors
* Added oven current state sensors (#175)
* Added descriptors to manifest (#181)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.7'.split('.') | map('int') %}

* Added OIM descaling sensor (#154)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.6'.split('.') | map('int') %}

* Modified dishwasher to include new functionality (@NickWaterton)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.5'.split('.') | map('int') %}

* Added beverage cooler support (@kksligh)
* Added dual dishwasher support (@jkili)
* Added initial espresso maker support (@datagen24)
* Added whole home water heater support (@seantibor)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.0'.split('.') | map('int') %}

* Initial support for built-in air conditioners (@DaveZheng)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.0'.split('.') | map('int') %}

* Initial support for Water Softeners (@npentell, @drjeff)
* Initial support for Opal Ice Makers (@mbcomer, @knobunc)
* Initial support for Microwaves (@mbcomer, @mnestor)
* Initial support for Coffee Makers (@alexanv1)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.5.0'.split('.') | map('int') %}

* Support for Oven Hood units (@digitalbites)
* Added extended mode support for ovens

{% endif %}

{% if version_installed.split('.') | map('int') < '0.4.3'.split('.') | map('int') %}

* Support for Portable, Split, and Window AC units (@swcrawford1, @mbrentrowe, @RobertusIT, @luddystefenson)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.4.0'.split('.') | map('int') %}

* Implemented Laundry Support (@warrenrees, @ssindsd)
* Implemented Water Filter Support (@bendavis, @tumtumsback, @rgabrielson11)
* Implemented Initial Advantium Support (@ssinsd)
* Additional authentication error handling (@rgabrielson11)
* Additional dishwasher functionality (@ssinsd)
* Introduced new select entity (@bendavis)
* Integrated new version of SDK

{% endif %}

#### Bugfixes

{% if version_installed.split('.') | map('int') < '2026.7.0'.split('.') | map('int') %}

* Made fridge temperature setting getters defensive [#529, #418, #503, #499]
* Fixed issue with laundry dryer sheet interpretation [#444]
* Fixed issue with oven temperatures displaying negative temperatures when using Celsius when oven is off

{% endif %}

{% if version_installed.split('.') | map('int') < '2026.5.0'.split('.') | map('int') %}

* Fixed dehumidifier sensors incorrectly typed (should be binary sensors)
* Fixed typing issue in oven target_temperature
* Avoid returning None for oven target_temperature [#457]
* Allow eco mode access for non-heating split ACs [#474]
* Fix oven off mode to use HA's STATE_OFF constant [#485]
* Restore appliance availability on state update [#495]
* Ignore non-printable serial numbers and fall back to MAC as unique device identifier [#502]

{% endif %}

{% if version_installed.split('.') | map('int') < '2026.2.0'.split('.') | map('int') %}

* Cooktop Sensor fixes [#440, #454]
* Persist ApplianceApis on reconnect to prevent duplicate entities [#464]

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.11.0'.split('.') | map('int') %}

* Climate heat mode setting [#433, #435]

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.5.0'.split('.') | map('int') %}

* Fixed temperature unit for ovens [#248, #328, #344]
* Water heater mode setting [#107]

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.5.0'.split('.') | map('int') %}

* Fixed helper deprecations

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.2.1'.split('.') | map('int') %}

* Fix for #339

{% endif %}

{% if version_installed.split('.') | map('int') < '2025.2.0'.split('.') | map('int') %}

* Updated SDK to fix broken types

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.14'.split('.') | map('int') %}

* Error checking socket status [#304]
* Error with setup [#301]
* Logger deprecations

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.13'.split('.') | map('int') %}

* Deprecations [#290] [#297]

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.12'.split('.') | map('int') %}

* Deprecations [#271]

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.13'.split('.') | map('int') %}

* Deprecations [#290] [#297]

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.12'.split('.') | map('int') %}

* Deprecations [#271]

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.11'.split('.') | map('int') %}

* Fixed convertable drawer issue (#243)
* Updated app types to include electric cooktops (#252)
* Updated clientsession to remove deprecation (#253)
* Fixed error strings
* Updated climate support for new flags introduced in 2024.2.0

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.10'.split('.') | map('int') %}

* Removed additional deprecated constants (#229)
* Fixed issue with climate entities (#228)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.9'.split('.') | map('int') %}

* Additional auth stability improvements (#215, #211)
* Removed deprecated constants (#218)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.8'.split('.') | map('int') %}

* Fixed issue with oven lights (#174)
* Fixed issues with dual dishwasher (#161)
* Fixed disconnection issue (#169)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.7'.split('.') | map('int') %}

* fixed issues with dishwasher (#155)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.6'.split('.') | map('int') %}

* Fixed region issues after setup (#130)
* Updated the temperature conversion (#137)
* UoM updates (#138)
* Fixed oven typo (#149)
* Updated light control (#144)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.3'.split('.') | map('int') %}

* Updated detection of invalid serial numbers (#89)
* Updated implementation of number entities to fix deprecation warnings (#85)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.2'.split('.') | map('int') %}

* Fixed issue with water heater naming when no serial is present

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.1'.split('.') | map('int') %}

* Fixed issue with water filter life sensor (@rgabrielson11)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.6.0'.split('.') | map('int') %}

* Updated deprecated icons (@mjmeli, @schmittx)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.5.0'.split('.') | map('int') %}

* Advantium fixes (@willhayslett)
* Fixed device info when serial not present (@Xe138)
* Fixed issue with ovens when raw temperature not available (@chadohalloran)
* Fixed issue where Split A/C temperature sensors report UOM incorrectly (@RobertusIT)
* Added convertable drawer mode, proximity light, and interior lights to fridge (@groto27, @elwing00)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.4.3'.split('.') | map('int') %}

* Bug fixes for laundry (@steveredden, @sweichbr)
* Fixed startup issue when encountering an unknown unit type(@chansearrington, @opie546)
* Fixed interpretation of A/C demand response power (@garulf)
* Fixed issues with updating disabled entities (@willhayslett)
* Advantium fixes (@willhayslett)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.4.1'.split('.') | map('int') %}

* Fixed an issue with dryer entities causing an error in HA (@steveredden)

{% endif %}

{% if version_installed.split('.') | map('int') < '0.4.0'.split('.') | map('int') %}

* Bug fixes for ovens (@TKpizza)
* Miscellaneous entity bug fixes/refinements

{% endif %}

{% endif %}
