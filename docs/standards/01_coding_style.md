# Coding Style

## 1. Imports (3-Group Standard)

All Python files **MUST** order imports into three groups separated by **a single blank line**:

1. **Python Standard Library**
2. **Third-party dependencies** (`homeassistant.*`, `gehomesdk`, `voluptuous`, `propcache`, etc.)
3. **Local `ge_home` relative imports**

### Correct Imports

```python
import asyncio
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import Entity
from gehomesdk import ErdCode, GeAppliance

from ..const import DOMAIN
from .base import ApplianceApi
```

### Guidelines & Exceptions

* **Explicit imports in new/updated files:** Avoid introducing new `from .const import *` or `from module import *` statements in implementation or test files; prefer explicit named imports.
* **Barrel `__init__.py` exports:** Package `__init__.py` files (e.g., `entities/__init__.py`) may re-export public symbols cleanly.
* **Avoid unnecessary `from __future__ import annotations`:** Use it only when forward references or circular `TYPE_CHECKING` imports require it.

## 2. Naming Standards

* **Modules, functions, variables, methods:** `snake_case`.
* **Classes and Exceptions:** `PascalCase` (HA-facing classes use `Ge*` / `*Api` / `Ha*Error` naming consistent with existing modules).
* **Constants and Enum members:** `UPPER_SNAKE_CASE`.
* **Async methods:** Prefix coroutine methods with `async_` (e.g., `async_setup`, `async_setup_entry`, `async_set_erd_value`).
* **Shared constants:** Place integration-wide config keys, timeouts, and service names in `custom_components/ge_home/const.py`, and device-quirk constants in `custom_components/ge_home/devices/const.py`.

## 3. Comment Style

Comments are **architectural signals**, not narration.

* **Rule:** Explain *why*, never *what*.
* **Quirks:** Always document *why* a device/firmware quirk exists (for example, malformed ERD payloads or model-specific behavior).

### Correct Comments

```python
# Preserve historical serial-first behavior for existing installs by
# writing the device identifier option explicitly.
```

### Forbidden Comments

```python
# Set initial_update to False
self.initial_update = False
```

## 4. Docstrings

* Required for all public classes, methods, and functions.
* Short, factual, technical (Google style preferred for new code).
* Do not restate parameter types already expressed in type annotations.

## 5. Typing Patterns

* Target **Python 3.14+** compatibility (matches `pyrightconfig.json` and `.vscode/settings.json`).
* Annotate all new or modified public function/method parameters and return types.
* Use modern built-in generics (`dict[...]`, `list[...]`, `set[...]`) and union syntax (`str | None`) in new code rather than `typing.Dict`, `typing.List`, or `typing.Optional`.
* Avoid `Any` — **do not use `Any` as a shortcut.** Treat `Any` as a last resort:
  * Prefer `object` (narrowed with `isinstance`), `TypedDict`, `Protocol`, `TypeVar`, or explicit unions (`int | float | str`) over `Any`.
  * Use Home Assistant's specific callback/data types (e.g., `AddEntitiesCallback`, `ConfigEntry`, `Mapping[str, str]`) instead of `Callable` or `dict[str, Any]`.
  * Only use `Any` at untyped external boundaries (such as Home Assistant overrides that require `Mapping[str, Any]` or raw JSON payloads before validation), and never let `Any` propagate into internal helpers.

## 6. Linting & Type Checking (`ruff`, `pyright`, & `pyrefly`)

Run workspace linting and type checking when writing code:

```powershell
.venv\Scripts\ruff.exe check custom_components tests
pyright
.venv\Scripts\pyrefly.exe check custom_components\ge_home --python-interpreter-path .venv\Scripts\python.exe
```

Matches `pyproject.toml`, `pyrightconfig.json`, and `.vscode/settings.json` (`typeCheckingMode: "strict"`, `pythonVersion: "3.14"`). Ensure modified and newly created files have zero new Ruff, Pyright, or Pyrefly errors/warnings (such as unsorted imports, bare `except:`, or unnecessary type conversions), and clean up pre-existing errors in files you touch when practical—working toward full `strict-typing` compliance (see `06_ha_quality_scale.md`). Dev dependencies (including `ruff` and `pyrefly`) are tracked in `requirements_dev.txt`. Also ensure `gehomesdk` ships a `py.typed` marker.

## 7. Hard Red Lines (Forbidden)

* Blocking I/O (`time.sleep`, synchronous `requests`) inside `async def` functions.
* Bare `except:`.
* Swallowing exceptions silently without logging or re-raising.
* Logging passwords, OAuth tokens, or session cookies.
* Defining raw ERD hex decoders or `ErdValueConverter` subclasses in `ha_gehome` (those belong in `gehomesdk`).
