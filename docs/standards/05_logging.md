# Integration Logging Standards

`ha_gehome` runs inside Home Assistant's Python logging pipeline. All modules **MUST** use standard `logging` and follow Home Assistant best practices so users can control log verbosity via `configuration.yaml` (`logger:` for `custom_components.ge_home`).

---

## 1. Core Rules

* **Module Logger:** Every module that logs MUST define `_LOGGER = logging.getLogger(__name__)` at module scope.
* **Never Configure Root Logging:** Do not call `logging.basicConfig()` or attach handlers anywhere in `custom_components/ge_home/`.
* **Log Unavailability Once (`log-when-unavailable`):** Log connection/appliance unavailability and recovery once on state transition rather than repeating on every retry or update cycle.
* **Use Lazy `%s` Formatting in New/Updated Code:** Pass arguments separately to `_LOGGER` calls so string interpolation is skipped when the log level is disabled.

### Correct

```python
_LOGGER.debug("Found %d appliance APIs", len(apis))
```

### Avoid (Eager f-strings in hot paths)

```python
_LOGGER.debug(f"Found {len(apis):d} appliance APIs")
```

---

## 2. Log Level Semantics

| Level | When to Use | Examples |
| :--- | :--- | :--- |
| `DEBUG` | Discovery counts, entity registration, normal state updates, token refresh lifecycle | `Found %d unregistered sensors to register` |
| `INFO` | Integration setup, `ConfigEntry` migrations, connection established | `Migration of entry %s to v4 successful` |
| `WARNING` | Recoverable anomalies, invalid serial fallback, reconnect retries, missing optional data | `Serial number for %s contains non-printable characters; falling back to MAC` |
| `ERROR` | Failed service calls, unrecoverable setup errors, unexpected exceptions | `Error setting ERD value` |

---

## 3. Credential & PII Redaction (Non-Negotiable)

### Never Log

* Account passwords (`CONF_PASSWORD`)
* OAuth2 `access_token`, `refresh_token` (`CONF_REFRESH_TOKEN`), or authorization codes
* MFA verification codes, session cookies, or `Authorization` headers
* Full `ConfigEntry.data` dictionaries (they contain `CONF_PASSWORD` and `CONF_REFRESH_TOKEN`)

When logging authentication or migration events, log only `entry_id`, `region`, or sanitized error types—never secret values. In `diagnostics.py`, always use `async_redact_data` to redact secrets and sensitive identifiers.
