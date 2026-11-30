# Home Assistant Quality Scale Checklist

Current status of `ha_gehome` (`custom_components/ge_home`) against the Home Assistant **Integration Quality Scale** (cumulative: **Bronze -> Silver -> Gold -> Platinum**).

See [docs/standards/06_ha_quality_scale.md](standards/06_ha_quality_scale.md) for the full rule definitions.

**Status Legend:**

* `[x]` **Done** — Implemented across the integration.
* `[~]` **Partial** — Partially implemented or needs migration across remaining modules.
* `[ ]` **Todo** — Not yet implemented.
* `[-]` **N/A (Exempt)** — Not applicable to this cloud-push integration's architecture.

---

## Summary Snapshot

| Tier | Status | Key Remaining Gaps |
| :--- | :--- | :--- |
| **Bronze** | Partial | `has-entity-name` |
| **Silver** | Partial | `test-coverage` (>95%) |
| **Gold** | Partial | `entity-translations`, `exception-translations`, `icon-translations` |
| **Platinum** | Complete | None |

---

## 1. Bronze Tier (Baseline)

* [x] **`action-setup`**: Sensor entity services (`set_timer`, `clear_timer`, `set_int_value`) registered in `async_setup()` via `services.py`.
* [-] **`appropriate-polling`**: N/A — `ge_home` is `iot_class: cloud_push` using WebSocket push updates.
* [x] **`brands`**: Custom integration / HACS; brand assets are outside core `manifest.json` scope (or managed via Home Assistant Brands).
* [~] **`common-modules`**: Uses `update_coordinator.py`, `devices/base.py`, `entities/common/ge_entity.py`; naming differs slightly from core's `coordinator.py` / `entity.py`.
* [x] **`config-flow`**: UI `GeHomeConfigFlow` and `GeHomeOptionsFlow` implemented in `custom_components/ge_home/config_flow.py`.
* [x] **`config-flow-test-coverage`**: Offline unit tests in `tests/test_config_flow.py` cover `user`, `reauth`, `mfa`, `options`, and all abort/error paths.
* [x] **`dependency-transparency`**: Depends on `gehomesdk` and `magicattr` pinned in `manifest.json`.
* [x] **`docs-actions`**: All services (`set_timer`, `clear_timer`, `set_int_value`) documented in `docs/actions_and_examples.md`.
* [-] **`docs-conditions`**: N/A — No custom automation conditions provided.
* [x] **`docs-high-level-description`**: High-level description and supported devices listed in `README.md`.
* [x] **`docs-installation-instructions`**: Manual and HACS installation + SmartHQ setup documented in `README.md` and `docs/configuration.md`.
* [x] **`docs-removal-instructions`**: Integration removal instructions documented in `docs/configuration.md`.
* [-] **`docs-triggers`**: N/A — No custom automation triggers provided.
* [x] **`entity-event-setup`**: `GeEntity` tracks lifecycle via `async_added_to_hass` / `async_will_remove_from_hass` and coordinator signals.
* [x] **`entity-unique-id`**: `GeErdEntity` and entity subclasses define `unique_id`.
* [~] **`has-entity-name`**: `GeEntity` enables `has_entity_name = True` (via `CONF_USE_LEGACY_NAMING = False`) for new installs and opt-in users; existing installs preserve `CONF_USE_LEGACY_NAMING = True` via v4 → v5 migration so un-renamed entity names do not change unexpectedly.
* [x] **`runtime-data`**: Uses `ConfigEntry.runtime_data` (`GeHomeConfigEntry = ConfigEntry[GeHomeUpdateCoordinator]`) across `__init__.py` and all platforms.
* [x] **`test-before-configure`**: `config_flow.py` validates credentials/MFA with `GeSmartHqLogin` before creating the entry.
* [x] **`test-before-setup`**: `async_setup_entry` raises `ConfigEntryNotReady` on `HaCannotConnect` and `ConfigEntryAuthFailed` on `HaAuthError`.

---

## 2. Silver Tier (Stability & UX)

* [x] **`action-exceptions`**: `ApplianceApi.async_set_erd_value` and `GeEntity._async_set_erd_value` translate SDK/network/auth failures to `HomeAssistantError` (`HaCannotConnect` / `HaAuthError`) and invalid inputs to `ServiceValidationError`, while entity actions and `services.py` validate inputs instead of swallowing errors.
* [x] **`config-entry-unloading`**: `async_unload_entry` resets the coordinator and removes entry data.
* [x] **`docs-configuration-parameters`**: `CONF_DEVICE_IDENTIFIER` and `CONF_PREFERRED_OVEN_MODE` options are documented in `README.md`.
* [x] **`docs-installation-parameters`**: Username, password, region, and MFA steps are documented in `README.md`.
* [x] **`entity-unavailable`**: `GeEntity.available` reflects `appliance.available and coordinator.online`.
* [x] **`integration-owner`**: `codeowners: ["@simbaja"]` set in `manifest.json`.
* [x] **`log-when-unavailable`**: `GeHomeUpdateCoordinator._update_availability_logging` logs once at `WARNING` when `online` transitions to `False` and once at `INFO` when restored, avoiding retry log spam.
* [x] **`parallel-updates`**: `PARALLEL_UPDATES = 0` defined across all 11 platform modules (`binary_sensor.py`, `button.py`, `climate.py`, `fan.py`, `humidifier.py`, `light.py`, `number.py`, `select.py`, `sensor.py`, `switch.py`, `water_heater.py`).
* [x] **`reauthentication-flow`**: `async_step_reauth` (including MFA handling) implemented in `config_flow.py`.
* [ ] **`test-coverage`**: Currently only `tests/test_oven_operation_modes.py` (5 tests); target >95% offline coverage across all modules.

---

## 3. Gold Tier (Polish & Diagnostics)

* [x] **`devices`**: `DeviceInfo` registered in `devices/base.py` with `identifiers`, `name`, `manufacturer`, `model`, `sw_version`, and validated `serial_number` (`hw_version` is not exposed by SmartHQ).
* [x] **`diagnostics`**: `diagnostics.py` implements config-entry and per-device diagnostics using `async_redact_data` for credentials/tokens and partial redaction (`redact_identifier`) for MAC/serial numbers; `_dump_appliance` and `gehomesdk`/`websockets` log filters scrub identifiers and query-string tokens.
* [-] **`discovery`**: N/A — Cloud-push SmartHQ integration without local mDNS/SSDP/zeroconf discovery.
* [-] **`discovery-update-info`**: N/A — No local network discovery.
* [x] **`docs-data-update`**: Cloud-push WebSocket behavior, initial roster timeout, periodic fallback, and reconnect backoff documented in `docs/troubleshooting.md`.
* [x] **`docs-examples`**: Action and automation YAML examples documented in `docs/actions_and_examples.md`.
* [x] **`docs-known-limitations`**: SmartHQ cloud dependency, ToS, serial/MAC quirks, and official GE integration note documented in `docs/troubleshooting.md`.
* [x] **`docs-supported-functions`**: Supported devices and per-appliance functions documented in `docs/supported_devices.md`.
* [x] **`docs-troubleshooting`**: MFA/ToS errors, entity ID stability, and debug logging documented in `docs/troubleshooting.md`.
* [x] **`docs-use-cases`**: Appliance control use cases and UI examples are included in `README.md`.
* [x] **`dynamic-devices`**: Coordinator dynamically dispatches new appliances on initial/state updates after startup and removes stale appliances on roster updates (`_async_remove_stale_devices`).
* [x] **`entity-category`**: `EntityCategory.DIAGNOSTIC` and `EntityCategory.CONFIG` are assigned across device modules for diagnostic sensors/alerts and configuration controls.
* [x] **`entity-disabled-by-default`**: Legacy compatibility selects and noisy/internal diagnostic metadata entities default to `entity_registry_enabled_default = False`.
* [~] **`entity-translations`**: Config/options/reauth strings exist in `translations/en.json`; entity names and states are not yet migrated to `translation_key`.
* [~] **`exception-translations`**: Config flow errors are translated in `translations/en.json`; service/action exception translations are not yet added.
* [ ] **`icon-translations`**: Move programmatic `icon` overrides to `icons.json` where appropriate.
* [x] **`reconfigure-flow`**: `async_step_reconfigure` in `config_flow.py` supports updating credentials/region (with MFA) and reloading the entry.
* [x] **`repair-issues`**: `GeHomeUpdateCoordinator` registers `issue_registry` repair issues for `terms_required` and `auth_failed` and clears them on reconnect.
* [x] **`stale-devices`**: Coordinator syncs device/entity registries in `update_coordinator.py`.

---

## 4. Platinum Tier (Strict Engineering)

* [x] **`async-dependency`**: `gehomesdk` is `asyncio`-native.
* [x] **`inject-websession`**: `update_coordinator.py` injects `async_get_clientsession(hass)`; `config_flow.py` intentionally uses `async_create_clientsession(self.hass)` for its isolated multi-step OAuth2/MFA login flow to avoid auth/cookie conflicts (verified as the only `async_create_clientsession` call in the integration).
* [x] **`strict-typing`**:
  * `ha_gehome`: `pyrightconfig.json` and `.vscode/settings.json` enforce `typeCheckingMode: "strict"` with 0 Pyright errors, 0 warnings, and Python 3.14+ native typing across the integration.
  * `gehomesdk`: PEP 561 `py.typed` marker added and packaged (`setup.py` / `MANIFEST.in`); public re-exports and strict typing pass with 0 Pyright errors.
