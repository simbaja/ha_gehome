# AGENTS.md

Instructions for AI coding agents working in `ha_gehome` (`ge_home`).

## Project Overview

`ha_gehome` is the Home Assistant custom integration (`custom_components/ge_home`) for GE WiFi-enabled (SmartHQ) appliances, built on top of `gehomesdk`.

Core subsystems:

- `custom_components/ge_home/__init__.py` — Integration setup, unload, and `ConfigEntry` schema migrations (`async_migrate_entry`).
- `custom_components/ge_home/config_flow.py` — Interactive OAuth2/MFA onboarding, reauthentication, and options flow (`CONF_DEVICE_IDENTIFIER`, `CONF_PREFERRED_OVEN_MODE`).
- `custom_components/ge_home/update_coordinator.py` — `GeHomeUpdateCoordinator` managing `GeWebsocketClient` lifecycle, reconnect backoff, HA device/entity registry sync, and coordinator updates.
- `custom_components/ge_home/devices/` — `ApplianceApi` subclasses (`base.py`, `oven.py`, `fridge.py`, etc.) mapping `ErdApplianceType` devices to their HA entities and encapsulating **model, brand, and firmware quirks**.
- `custom_components/ge_home/entities/` — Home Assistant entity wrappers (`common/ge_entity.py`, `common/ge_erd_entity.py`, platform base classes, and appliance-specific entity logic/converters).
- `custom_components/ge_home/*.py` — Home Assistant platform entry points (`sensor.py`, `binary_sensor.py`, `climate.py`, `select.py`, `switch.py`, `water_heater.py`, etc.).

## SDK vs. Integration Separation

A strict architectural boundary separates `gehomesdk` (the protocol library) from `ha_gehome` (the Home Assistant integration):

- **Belongs in `gehomesdk` (SDK):**
  - All ERD code definitions (`ErdCode`, `ErdCodeClass`, `ErdDataType`, `ErdApplianceType`).
  - All typed ERD value objects (`erd/values/`) and hex-to-Python converters (`erd/converters/`).
  - Central ERD registry (`erd_configuration.py`) and `ErdEncoder`.
  - SmartHQ WebSocket/HTTP transport, OAuth2/MFA login, token refresh, and `GeAppliance` caching.
- **Belongs in `ha_gehome` (Integration):**
  - Home Assistant entities, platforms, services, `ConfigEntry` flows, translations, and coordinator/reconnect orchestration.
  - **Device & model quirks:** Brand/serial-number fallbacks, model-specific entity filtering or overrides, HA-specific option lists, unit/enum-to-HA-state conversions, operation mode ordering, and UI/service workarounds.

**Rule:** Never define raw ERD hex codes, `ErdValueConverter` subclasses, or SmartHQ wire-protocol parsing inside `ha_gehome`. If a new ERD or hex converter is needed, implement it in `gehomesdk` first, bump the SDK version in `manifest.json`, and consume it here. Conversely, never push Home Assistant–specific quirks down into `gehomesdk`.

## Commands

Run all commands from the repository root using the project virtual environment:

- **Run test suite:**

  ```powershell
  .venv\Scripts\python.exe -m unittest discover -s tests
  ```

- **Run a single test file:**

  ```powershell
  .venv\Scripts\python.exe -m unittest tests/entities/oven/test_oven_operation_modes.py
  ```

- **Lint & type check (`ruff`, `pyright`, & `pyrefly` workspace validation):**

  ```powershell
  .venv\Scripts\ruff.exe check custom_components tests
  pyright
  .venv\Scripts\pyrefly.exe check custom_components\ge_home --python-interpreter-path .venv\Scripts\python.exe
  ```

  Verify that any modified or newly added files introduce zero new Ruff, Pyright, or Pyrefly errors/warnings (dev dependencies are listed in `requirements_dev.txt`; Ruff config lives in `pyproject.toml`).

## Governance & Standards

All changes must adhere to the repository standards in `docs/standards/`:

- `docs/standards/00_meta_rules.md` — Core principles, SDK vs. integration boundary, scratchpad rule, and feature workflows.
- `docs/standards/01_coding_style.md` — 3-group import sorting, naming, typing patterns, and forbidden constructs.
- `docs/standards/02_documentation.md` — Module docstrings, Tier 1/2/3 visual hierarchy, Google-style docstrings, and "why" comments for quirks.
- `docs/standards/03_testing.md` — Offline `unittest` rules, `asyncio.run(...)` patterns, and mocking `hass` / `GeAppliance`.
- `docs/standards/04_architecture.md` — SDK vs. integration boundary, coordinator lifecycle, `ApplianceApi` quirks, and entity registration.
- `docs/standards/05_logging.md` — Standard `_LOGGER = logging.getLogger(__name__)` usage, log levels, lazy formatting, and secret redaction.
- `docs/standards/06_ha_quality_scale.md` — Home Assistant Integration Quality Scale (Bronze/Silver/Gold/Platinum) rules for `ha_gehome` and `gehomesdk`.

## Priority of Thought

When designing or reviewing changes, apply the standards in this order:

1. **Meta-Rules (`00`)**: Does this respect the SDK vs. integration boundary, async safety, and credential hygiene?
2. **Architecture (`04`)**: Does this belong in `devices/` (quirks/API), `entities/` (HA wrappers), `update_coordinator.py`, or `gehomesdk`?
3. **Testing (`03`)**: How will this be verified offline with deterministic inputs and mocks?
4. **Logging (`05`)**: Are lifecycle events and device quirks logged cleanly without PII, passwords, or OAuth tokens?
5. **Coding Style (`01`)**: Are imports grouped, types annotated, and blocking calls avoided?
6. **Documentation (`02`)**: Are non-obvious quirks and HA workarounds explained with "why" comments and docstrings?

## Key Guardrails

- **Never log or commit secrets:** Never log passwords, OAuth2 `access_token` / `refresh_token` values, cookies, or authorization headers. Never commit `secrets.py`, `credentials.py`, or real account data.
- **No network calls in tests:** Unit tests must run 100% offline without live SmartHQ accounts or network I/O.
- **Async-only I/O:** Never use blocking calls (`time.sleep`, synchronous `requests`) on Home Assistant's event loop.
- **Respect the SDK boundary:** Put ERDs and hex converters in `gehomesdk`; put HA entity mappings and device/firmware quirks in `ha_gehome`.
- **Lint & type-check gate:** Run `ruff`, `pyright`, `pyrefly`, and `unittest` when writing code; ensure all tests pass and no new lint/type errors or warnings are introduced. When editing documentation, ensure Markdown passes `.markdownlint.json` rules.
- **Scratchpad rule:** Write any temporary scripts, payload dumps, or throwaway analysis to `.scratchpad/` (git-ignored), never to the repository root or `custom_components/`.
