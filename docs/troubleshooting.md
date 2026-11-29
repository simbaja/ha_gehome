# Data Updates, Limitations & Troubleshooting

## How Data Updates Work (`cloud_push`)

* **Real-Time WebSocket Push:** `ha_gehome` uses `iot_class: cloud_push` via `gehomesdk`'s `GeWebsocketClient`. State changes from SmartHQ are pushed directly to Home Assistant without polling.
* **Startup & Roster Sync:** On startup, the coordinator waits for the SmartHQ appliance roster and initial ERD updates (up to `INITIAL_UPDATE_TIMEOUT` = 10s) before registering entities and removing stale devices.
* **Periodic Fallback Poll:** While connected, a background task requests appliance updates every `STATE_UPDATE_INTERVAL` (30s) to keep state fresh for appliances that omit certain push frames.
* **Automatic Reconnect Backoff:** On disconnect, the coordinator retries with exponential backoff (`MIN_RETRY_DELAY` = 15s up to `MAX_RETRY_DELAY` = 1800s with jitter) and surfaces a persistent notification after `NOTIFY_AFTER_RETRIES` (5) failed attempts.

---

## Known Limitations

* **Cloud Dependency:** Requires an active internet connection and SmartHQ cloud availability; local-only control is not supported by SmartHQ's WebSocket protocol.
* **Terms of Use Requirement:** SmartHQ periodically requires accepting updated Terms of Use in the SmartHQ app or [GE Appliances Account](https://accounts.brillion.geappliances.com) before login or token refresh succeeds.
* **Model & Firmware Variations:** Exposed entities depend on the ERDs your specific appliance firmware reports. Some models report non-printable or all-zero serial numbers on ERD `0x0002`, in which case `ha_gehome` automatically falls back to the appliance MAC address.
* **Official GE Integration:** GE has an official SmartHQ integration at [geappliances/geappliances-smarthq-integration](https://github.com/geappliances/geappliances-smarthq-integration) using the newer Digital Twin API. You may wish to evaluate it if your appliance is better supported there.

---

## Troubleshooting

### Login Fails with "Terms Required" or `invalid_auth`

1. Sign in at [GE Appliances Account](https://accounts.brillion.geappliances.com) in a browser and accept any pending Terms of Use.
2. Verify you selected the correct region (`US` vs. `EU`).
3. If your account uses MFA, submit the emailed verification code promptly before it expires.

### Entity IDs Changed or Duplicate Entities Appeared

* If `device_identifier` is set to `serial_or_mac` and an appliance intermittently reports an invalid serial number, falling back to MAC can change `entity_id`s.
* Consider switching `device_identifier` to `mac_or_serial` under **Configure** and removing any orphaned entities from **Settings → Devices & Services → Entities**.

### Enabling Debug Logging

Add the following to `configuration.yaml` and restart Home Assistant to capture detailed `ge_home` and `gehomesdk` logs (never share logs containing passwords or tokens):

```yaml
logger:
  default: warning
  logs:
    custom_components.ge_home: debug
    gehomesdk: debug
```
