# Home Assistant Quality Scale Standards (Platinum Target)

This document codifies the Home Assistant **Integration Quality Scale** (Bronze, Silver, Gold, and Platinum) expectations for `ha_gehome` (`custom_components/ge_home`).

New code must follow these standards, and existing modules should be migrated toward them incrementally without breaking existing entity `unique_id`s or user automations.

See [docs/quality_scale_checklist.md](../quality_scale_checklist.md) for the live status checklist of where `ha_gehome` currently stands on each rule.

---

## 1. Platinum Rules

1. **`async-dependency`:** `gehomesdk` and all runtime dependencies must be 100% `asyncio`-native with no blocking I/O on Home Assistant's event loop.
2. **`inject-websession`:** Pass Home Assistant's shared `aiohttp.ClientSession` (`async_get_clientsession(hass)`) into `gehomesdk` clients; never create standalone `aiohttp.ClientSession` instances inside `ha_gehome`.
3. **`strict-typing`:**
   * All `ha_gehome` modules must target zero type errors under strict static checking (`pyright` / `mypy`). Fix pre-existing type errors in touched files and introduce zero new errors.
   * `gehomesdk` must ship a PEP 561 `py.typed` marker and full type annotations on all public APIs.

---

## 2. Gold Rules (UX, Diagnostics & Polish)

* **`has-entity-name` & `entity-translations` / `icon-translations`:**
  * New entities should set `_attr_has_entity_name = True` and use `translation_key` backed by `translations/en.json` (and `icons.json` where applicable), rather than constructing full display names manually.
  * Preserve existing `unique_id` formats for legacy entities so upgrades do not orphan user automations or dashboards.
* **`devices`:** Register complete `DeviceInfo` (`manufacturer`, `model`, `sw_version`, `hw_version`, `serial_number` when valid) while preserving `ha_gehome` serial/MAC quirks (e.g., rejecting non-printable certificate bytes on ERD `0x0002`).
* **`diagnostics`:** Implement `diagnostics.py` (`async_get_config_entry_diagnostics` / `async_get_device_diagnostics`) using `homeassistant.components.diagnostics.async_redact_data` to strip `CONF_PASSWORD`, `CONF_REFRESH_TOKEN`, tokens, and sensitive identifiers.
* **`reconfigure-flow`:** Support `async_step_reconfigure` in `config_flow.py` alongside `async_step_reauth` and `OptionsFlow`.
* **`repair-issues`:** Use `homeassistant.helpers.issue_registry.async_create_issue` for actionable, persistent user-facing problems (e.g., broken credentials or required terms acceptance) and clear the issue once resolved.
* **`docs-*` (Documentation Completeness):** Keep `README.md` / `info.md` up to date with supported appliances, installation steps, configuration/options parameters, all services/actions, and removal/troubleshooting instructions.

---

## 3. Silver Rules (Stability & Error Handling)

* **`action-exceptions`:** Entity actions and integration services must raise `ServiceValidationError` for invalid user input/state and `HomeAssistantError` for device or SmartHQ communication failures—never fail silently.
* **`config-entry-unloading`:** `async_unload_entry` must cleanly unload all platforms, disconnect `GeWebsocketClient`, and cancel any background reconnect/updater tasks.
* **`entity-unavailable` & `log-when-unavailable`:**
  * Entities must report `available = False` when the appliance or SmartHQ connection is offline.
  * Log unavailability/reconnection **once on state transition** (at `WARNING`/`INFO`), not repeatedly on every polling or reconnect cycle.
* **`parallel-updates`:** Declare `PARALLEL_UPDATES` in platform modules (`sensor.py`, `switch.py`, `select.py`, etc.) to bound concurrent entity updates/commands appropriately.
* **`reauthentication-flow`:** Raise `ConfigEntryAuthFailed` on `GeAuthFailedError` / `GeNotAuthenticatedError` so Home Assistant triggers `async_step_reauth`.
* **`integration-owner`:** Keep `codeowners` accurate in `custom_components/ge_home/manifest.json`.
* **`test-coverage`:** Target >95% automated offline test coverage across all modules, including every `ConfigFlow`, `OptionsFlow`, and `ReauthFlow` branch.

---

## 4. Bronze Rules (Baseline Architecture)

* **`action-setup`:** Register integration-level services in `async_setup()` (in `__init__.py`), not dynamically per config entry in `async_setup_entry()`.
* **`runtime-data`:** Prefer `ConfigEntry.runtime_data` (typed `GeHomeConfigEntry`) over `hass.data[DOMAIN][entry.entry_id]` when modernizing entry setup/unload.
* **`entity-unique-id`:** Every entity must expose a stable `unique_id`.
* **`entity-event-setup`:** Entities must subscribe to coordinator/appliance updates in `async_added_to_hass` and clean up listeners in `async_will_remove_from_hass`.
* **`test-before-configure` & `test-before-setup`:** Validate SmartHQ connectivity/auth in `config_flow.py` before creating an entry, and raise `ConfigEntryNotReady` / `ConfigEntryAuthFailed` in `async_setup_entry` on startup failure.
