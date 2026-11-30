# Meta-Rules & Philosophy

These directives govern all development in `ha_gehome` (`custom_components/ge_home`). Deviation is considered a defect.

## 1. Primary Goals

1. **Strict SDK vs. Integration Separation:** `gehomesdk` owns the SmartHQ protocol, ERD definitions, value types, and hex converters. `ha_gehome` owns Home Assistant integration behavior, entity/device abstractions, and **appliance/firmware quirks**.
2. **Home Assistant Event-Loop Safety:** All setup, coordinator updates, and entity service calls must be `asyncio`-safe and never block Home Assistant's event loop.
3. **Backwards Compatibility for Existing Installs:** Entity `unique_id` formats, `ConfigEntry` migrations (`async_migrate_entry`), and options defaults must preserve existing user automations and dashboards whenever possible.
4. **Resilience to Noisy Appliance Data:** Real-world GE/SmartHQ appliances emit unexpected serial numbers, partial ERD caches, and transient disconnects. Handle missing or malformed values gracefully without crashing platform setup.
5. **Strict Credential Hygiene:** Passwords, OAuth2 `refresh_token` / `access_token` values, and MFA codes must never be logged or committed to source control.

## 2. SDK vs. Integration Boundary

When deciding where a change belongs, apply this boundary rule:

| Concern | Repository | Examples |
| :--- | :--- | :--- |
| ERD hex codes (`ErdCode`), `ErdCodeClass`, `ErdDataType` | `gehomesdk` | Adding `ErdCode.MY_NEW_FEATURE` |
| Wire hex <-> Python `ErdValueConverter` & value types | `gehomesdk` | Parsing bitmasks, structs, enums in `erd/converters/` & `erd/values/` |
| `erd_configuration.py` registry & `ErdEncoder` | `gehomesdk` | Mapping `ErdCode` to converter |
| WebSocket/HTTP transport, OAuth2/MFA login, `GeAppliance` cache | `gehomesdk` | Token refresh, WSS reconnect |
| **Model, brand, and firmware quirks** | `ha_gehome` | Serial fallback to MAC (`_is_valid_serial`), brand prefix overrides, suppressing unsupported entities |
| Home Assistant entity mapping & UI behavior | `ha_gehome` | `ApplianceApi.get_all_entities()`, icon/name/device_class overrides, `operation_modes.py` |
| HA `ConfigEntry`, options flow, migrations, translations | `ha_gehome` | `config_flow.py`, `async_migrate_entry`, `translations/en.json` |
| HA coordinator lifecycle & registry sync | `ha_gehome` | `GeHomeUpdateCoordinator`, backoff/retry notifications, entity services |

**Hard Rule:** Never implement raw ERD hex parsing or `ErdValueConverter` subclasses in `ha_gehome`. Implement protocol additions in `gehomesdk` first, bump the pinned `gehomesdk` version in `custom_components/ge_home/manifest.json`, and then wire the entities in `ha_gehome`.

## 3. The Scratchpad Rule

**Agent Rule:** All temporary scripts, payload captures, or throwaway analysis artifacts MUST be written to `.scratchpad/`. This directory is git-ignored. Do not write temporary files to the repository root or `custom_components/ge_home/`.

## 4. Compliance Checklist

Before considering a change complete:

* [ ] Offline `unittest` suite passes (`.venv\Scripts\python.exe -m unittest discover -s tests`).
* [ ] `ruff`, `pyright`, and `pyrefly` report no new lint or type errors/warnings in modified or added files.
* [ ] Markdown documentation is clean against `.markdownlint.json` rules when editing docs.
* [ ] SDK vs. integration boundary is respected (no raw ERD converters in `ha_gehome`).
* [ ] Async code paths contain no blocking I/O (`time.sleep`, synchronous `requests`).
* [ ] `ConfigEntry` changes include a corresponding `async_migrate_entry` step if schema/options change.
* [ ] No credentials, tokens, or PII appear in logs, tests, or committed files.

## 5. Feature Workflows

### Adding Support for a New ERD or Appliance Feature

1. **Verify SDK Support:** Confirm the `ErdCode` and typed converter exist in `gehomesdk` (if not, add them to `gehomesdk` first).
2. **Update `ApplianceApi`:** Wire the entity in `custom_components/ge_home/devices/<appliance>.py` (or `get_appliance_api_type` in `devices/__init__.py` for a new appliance type).
3. **Add/Reuse Entity Wrapper:** Use `entities/common/` base classes (`GeErdSensor`, `GeErdSwitch`, `GeErdSelect`, etc.) or add appliance-specific entity logic under `entities/<appliance>/`.
4. **Test:** Add offline unit tests in `tests/` covering entity logic, option ordering, or quirk handling.

### Adding a Device, Brand, or Firmware Quirk

1. **Confirm It Is a Quirk:** If the issue is incorrect hex decoding, fix the converter in `gehomesdk`. If the issue is model-specific entity behavior, invalid/garbage metadata (e.g., certificate bytes in serial ERD), or HA-specific presentation, handle it in `ha_gehome`.
2. **Encapsulate in `devices/` or `entities/`:** Keep quirk logic localized to the relevant `ApplianceApi` subclass, `devices/base.py`, or `entities/<appliance>/` helper with a clear "why" comment referencing the affected behavior or issue.
3. **Test:** Add a deterministic unit test in `tests/` reproducing the quirk condition and verifying the fallback.
