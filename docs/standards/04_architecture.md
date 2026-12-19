# Architecture Patterns

This document describes the core architectural boundaries, SDK separation, and data flows of `ha_gehome` (`custom_components/ge_home`).

---

## 1. SDK vs. Integration Separation

`gehomesdk` and `ha_gehome` have strictly separated responsibilities:

```text
gehomesdk (Protocol & Data SDK)            ha_gehome (Home Assistant Integration)
─────────────────────────────────          ──────────────────────────────────────
• SmartHQ WSS / HTTP / OAuth2 / MFA        • ConfigFlow, OptionsFlow, Migrations
• GeAppliance & ERD caches                 • GeHomeUpdateCoordinator & Backoff
• ErdCode, ErdCodeClass, ErdDataType       • ApplianceApi & Device/Model Quirks
• erd/values/ & erd/converters/ (hex)      • GeEntity / GeErdEntity & HA Platforms
• erd_configuration.py & ErdEncoder        • HA Services, Translations, DeviceInfo
```

### Boundary Rules

1. **ERDs and Converters Live in `gehomesdk`:**
   * All `ErdCode` enum entries, `ErdCodeClass` / `ErdDataType` classifications, typed value objects (`erd/values/`), and hex-to-Python converters (`erd/converters/`) MUST be defined in `gehomesdk`.
   * `ha_gehome` consumes decoded Python values from `GeAppliance.get_erd_value(...)` and sends commands via `GeAppliance.async_set_erd_value(...)`.
2. **Quirks Live in `ha_gehome`:**
   * Hardware, firmware, brand, and model quirks that affect Home Assistant presentation or behavior belong in `ha_gehome` (`devices/` or `entities/`).
   * Examples of quirks in `ha_gehome`:
     * Rejecting invalid/non-printable serial numbers (e.g., certificate bytes on ERD `0x0002`) and falling back to MAC address (`devices/base.py`).
     * Brand resolution from model prefix exceptions (`BRAND_SPECIAL_PREFIXES`, `BRAND_FIRST_LETTER_MAP` in `devices/const.py`).
     * Hiding, overriding, or re-labeling entities for specific appliance models or capabilities.
     * Ordering HA-specific option lists (e.g., `entities/oven/operation_modes.py`) or translating SDK enums to HA states.

---

## 2. Package Structure

```text
custom_components/ge_home/
├── __init__.py                 # Integration setup, unload, ConfigEntry migrations
├── config_flow.py              # OAuth2/MFA login, reauth, and options flows
├── const.py                    # Domain, timeouts, config keys, service names
├── exceptions.py               # HaAuthError, HaCannotConnect
├── manifest.json               # HA manifest & pinned gehomesdk requirement
├── services.yaml               # HA entity service schemas
├── update_coordinator.py       # GeHomeUpdateCoordinator (client lifecycle & dispatch)
├── <platform>.py               # HA platform entry points (sensor, binary_sensor, etc.)
├── devices/                    # ApplianceApi subclasses & device/model quirks
│   ├── __init__.py             # ErdApplianceType -> ApplianceApi mapping
│   ├── base.py                 # ApplianceApi base, DeviceInfo, serial/MAC quirks
│   ├── const.py                # Brand prefix quirk tables
│   └── <appliance>.py          # Appliance-specific entity lists & quirks
└── entities/                   # Home Assistant entity wrappers
    ├── common/                 # GeEntity, GeErdEntity, shared platform base classes
    └── <appliance>/            # Appliance-specific entities, options, converters
```

---

## 3. Data Flow: SmartHQ to Home Assistant

```mermaid
flowchart LR
    SDK["gehomesdk (GeWebsocketClient / GeAppliance)"] -->|Decoded ERD Events| COORD["GeHomeUpdateCoordinator"]
    COORD -->|Instantiates| API["ApplianceApi (devices/)"]
    API -->|Creates & Applies Quirks| ENT["GeEntity / GeErdEntity (entities/)"]
    ENT -->|Updates State| HA["Home Assistant State Machine"]

    HA -->|Entity Action / Service| ENT
    ENT -->|async_set_erd_value| SDK
```

### Key Invariants

1. **Lazy Platform Discovery:** `GeHomeUpdateCoordinator` waits for `EVENT_GOT_APPLIANCE_LIST` and initial ERD updates (`all_appliances_updated` / `INITIAL_UPDATE_TIMEOUT`), then fires `signal_ready` so each platform (`sensor.py`, `switch.py`, etc.) registers only entities whose ERDs are present (or explicitly required).
2. **Identifier Stability (`unique_id`):** `CONF_DEVICE_IDENTIFIER` (`serial_or_mac` for migrated v4 installs, `mac_or_serial` for new installs) governs `ApplianceApi.entity_identifier` and entity `unique_id`s. The identifier is stored per appliance in `ConfigEntry.data` (`CONF_ENTITY_IDENTIFIERS`) and pinned before entities are built, because the reported serial can be empty at startup. Never change `unique_id` formats without a migration or explicit compatibility plan.
3. **Auth & Token Persistence:** When `GeWebsocketClient` rotates `refresh_token`, `GeHomeUpdateCoordinator` persists the updated `CONF_REFRESH_TOKEN` to `ConfigEntry.data` so restarts do not re-trigger MFA.
4. **Error Mapping:** `GeAuthFailedError` / `GeNotAuthenticatedError` map to `ConfigEntryAuthFailed` (reauth flow); transient connection/server failures map to `ConfigEntryNotReady` or coordinator retry backoff.
