# Testing Standards

This document defines the reliability, isolation, and structure standards for the `ha_gehome` test suite.

These standards optimize for:

* **100% Offline Determinism:** Zero network calls, live SmartHQ credentials, or running Home Assistant instances required.
* **Fast Local Execution:** Tests run directly in the project `.venv` using standard-library `unittest`.
* **Quirk & Integration Coverage:** Deterministic verification of device quirks, entity state formatting, option ordering, and coordinator/migration logic.

---

## 1. Test Runner & Async Execution

* **Runner:** Standard-library `unittest` (no extra test-runner dependency required in `.venv`).
* **Command:** `.venv\Scripts\python.exe -m unittest discover -s tests`
* **Single Test File:** `.venv\Scripts\python.exe -m unittest tests/entities/oven/test_oven_operation_modes.py`
* **Async Tests:** Use `unittest.IsolatedAsyncioTestCase` or wrap coroutines with `asyncio.run(...)`.

```python
import asyncio
import unittest


class TestExampleAsync(unittest.TestCase):
    def test_async_behavior(self) -> None:
        async def _run() -> None:
            ...

        asyncio.run(_run())
```

---

## 2. Directory Structure & Naming

Place unit tests under `tests/` mirroring the layout of `custom_components/ge_home/`. Every `tests/` subdirectory **must** include an `__init__.py` so `unittest discover -s tests` recurses into it:

```text
tests/
├── __init__.py
├── test_config_flow.py
├── test_diagnostics.py
├── test_init.py
├── test_platforms.py
├── test_services.py
├── test_update_coordinator.py
├── devices/
│   ├── __init__.py
│   ├── test_base.py
│   └── test_<appliance>.py
└── entities/
    ├── __init__.py
    ├── common/
    │   ├── __init__.py
    │   └── test_ge_entity.py
    └── <appliance>/
        ├── __init__.py
        └── test_<entity_or_feature>.py
```

Organize tests by **module under test** (not by rule or PR), and keep mock helpers small and local to each test file. When importing isolated helper modules directly (to avoid pulling in full Home Assistant runtime dependencies when unnecessary), `importlib.util.spec_from_file_location` may be used as shown in `tests/entities/oven/test_oven_operation_modes.py`.

---

## 3. Mandatory Offline Isolation

Tests MUST NOT:

* Open real TCP, HTTP, or WebSocket connections.
* Read `secrets.py`, `credentials.py`, or environment credentials.
* Call `time.sleep` or depend on wall-clock timing.

Mock `HomeAssistant`, `ConfigEntry`, `GeAppliance`, and `GeWebsocketClient` using `unittest.mock` (`MagicMock`, `AsyncMock`, `patch`).

---

## 4. What Each Layer Must Test

### 4.1 Device Quirks & `ApplianceApi`

* Serial/MAC fallback logic (`_is_valid_serial`, `_is_valid_mac`, `serial_or_mac`, `mac_or_serial`), including non-printable certificate payloads and all-zero serials.
* Brand detection quirks (`BRAND_FIRST_LETTER_MAP`, `BRAND_SPECIAL_PREFIXES`).
* Model-specific entity filtering or overrides.

### 4.2 Entities & Option Helpers

* State stringification and compound SDK value handling (`compound_state_field`).
* Option ordering and converter helpers (e.g., `order_operation_modes`, `BoolConverter`, `OptionsConverter`).
* `unique_id` and `name` formatting across identifier modes.

### 4.3 Coordinator, Config Flow & Migrations

* `async_migrate_entry` transitions (v1 -> v2 -> v3 -> v4) preserving `unique_id`, normalized `CONF_USERNAME` / `CONF_REGION`, and existing options.
* Reconnect/backoff and auth-failure vs. transient-error handling.
* `ConfigFlow`, `OptionsFlow`, `ReconfigureFlow`, and `ReauthFlow` validation (including every abort and error path) without live SmartHQ network calls.
* Target >95% offline test coverage across integration modules (per Gold/Platinum quality scale).

---

## 5. Anti-Patterns (Forbidden)

* ❌ Live network requests or real SmartHQ credentials in tests.
* ❌ `time.sleep(...)` or flaky timing-dependent assertions.
* ❌ Testing `gehomesdk` hex converters in `ha_gehome` (hex converter tests belong in `gehomesdk`).

---

## 6. Definition of Done

A feature or fix is complete only when:

* [ ] New or modified behavior (including device quirks) has deterministic offline unit tests in `tests/`.
* [ ] Full suite passes: `.venv\Scripts\python.exe -m unittest discover -s tests`.
* [ ] Workspace lint and type checks pass with no new errors or warnings: `.venv\Scripts\ruff.exe check custom_components tests`, `pyright`, and `.venv\Scripts\pyrefly.exe check custom_components\ge_home --python-interpreter-path .venv\Scripts\python.exe`.
