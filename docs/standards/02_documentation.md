# Documentation & Commenting Standards

This document defines the **Documentation and Commenting Standards** for `ha_gehome`.

It exists to:

* Preserve Home Assistant integration intent and `ConfigEntry` migration invariants
* Document **appliance, brand, and firmware quirks** so future contributors understand why workarounds exist
* Maximize scanability in large coordinator, config flow, and device modules

---

## 1. Scope & Applicability

Documentation strictness scales with module complexity and architectural importance.

| Layer | Strictness | Requirements |
| :--- | :--- | :--- |
| **Coordinator & Config Flow (`update_coordinator.py`, `config_flow.py`, `__init__.py`)** | **High** | Module docstring, Tier 1/2/3 hierarchy for large files, Google-style docstrings, lifecycle/migration "why" comments |
| **Device APIs & Quirks (`devices/`)** | **High** | Docstrings on `ApplianceApi` subclasses and quirk helpers; explicit "why" comments for model/brand/firmware workarounds |
| **Common Entity Base Classes (`entities/common/`)** | **Medium** | Google-style docstrings, attribute/unit conversion "why" comments |
| **Appliance-Specific Entities (`entities/<appliance>/`)** | **Lightweight** | Concise class/method docstrings; no structural region overhead on small files |

> **Rule:** Do not add Tier 1/2/3 structural headers or regions to small, single-purpose files (under ~200 lines).

---

## 2. Module-Level Documentation

Every non-trivial module must begin with a module docstring describing its role.

```python
"""Data update coordinator for GE Home (SmartHQ) Appliances."""
```

---

## 3. Structural Hierarchy & Navigation (Large Files)

Files exceeding ~250 lines or spanning multiple responsibilities (such as `update_coordinator.py`, `config_flow.py`, `devices/base.py`) should use a three-tier visual hierarchy:

### Tier 1: Major Divisions

Used for major architectural splits within large modules.

* **Style:** Bold Uppercase, Triple Hashes (`# ### SECTION NAME ###`)
* **Buffer:** 2 blank lines above / below

### Tier 2: Functional Groups

Used for conceptual grouping within a division.

* **Style:** Mixed case, Triple Dashes (`# --- Group Name ---`)
* **Buffer:** 1 blank line above / below

### Tier 3: Collapsible Regions

Used to group 3–5 closely related methods.

* **Style:** `# region Name` ... `# endregion`
* **Rules:** Do NOT nest regions; include a short summary comment immediately after `# region Name`; always pair every `# region` with `# endregion`.

```python
# region Public Properties
# Expose coordinator state and user-configured options to platforms.

@property
def all_appliances_updated(self) -> bool:
    """Return True if all appliances have received an initial update."""
    return all(a.initialized for a in self.appliances)

# endregion
```

---

## 4. Technical Docstrings

All public classes, methods, and functions require docstrings.

* **Format:** Google Python Style Guide for all new/updated code.
* **Voice:** Imperative ("Return the field that should be the entity state." not "Returns the field...").
* **Focus:** Document side effects, Home Assistant registry/entity behavior, and quirk assumptions rather than repeating type hints.

```python
def _is_valid_serial(serial: str | None) -> bool:
    """Determine whether a serial number is usable as an identifier.

    Rejects blank/whitespace-only values, all-zero values, and values
    containing non-printable characters (e.g., certificate data on ERD
    0x0002).
    """
```

---

## 5. Quirk & Architectural Signals ("Why" Comments)

Comments must explain **design intent, Home Assistant constraints, or appliance quirks**, not narrate Python syntax.

```python
# Compound SDK values (e.g., FridgeWaterFilterStatus, FridgeModelInfo)
# should display the primary field, not the whole object repr.
```

```python
# Present for MFA (and all newly-configured) accounts. When set, the SDK
# authenticates via the OAuth refresh token instead of the password login,
# avoiding re-triggering the MFA email challenge on every reconnect.
```

---

## 6. Temporal Markers

Time-sensitive workarounds or technical debt must use explicit markers:

```python
# TODO: Consolidate duplicate platform entity discovery into a shared helper.
# TEMP: Keep legacy serial-first fallback until v5 config migration.
# DEBT: Legacy typing aliases remain until module cleanup.
```

Unmarked temporal comments are prohibited.

---

## 7. Summary Checklist

Before committing:

* [ ] Module docstring present on non-trivial modules
* [ ] Public interfaces documented (Google style)
* [ ] Device/firmware quirks clearly explained with "why" comments
* [ ] Structural hierarchy applied only where file size/complexity warrants it
* [ ] Region parity verified (every `# region` has a matching `# endregion`)
