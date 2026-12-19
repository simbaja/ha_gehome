# Configuration, Options & Removal

## Prerequisites

1. Register your appliance(s) in the [GE SmartHQ](https://www.geappliances.com/connect) app.
2. Open [GE Appliances Account](https://accounts.brillion.geappliances.com) in a browser to verify your credentials and **accept the Terms of Use** (required before the integration can log in).

---

## Initial Setup (UI Config Flow)

1. In Home Assistant, go to **Settings → Devices & Services → Add Integration**.
2. Search for **GE Home (SmartHQ)**.
3. Enter:
   * **Username:** Email address used for your SmartHQ account.
   * **Password:** SmartHQ account password.
   * **Region:** `US` or `EU`.
4. **Multi-Factor Authentication (MFA):** If MFA is enabled on your account, the integration prompts for the one-time verification code emailed by SmartHQ (with an option to resend the code). MFA is only required during initial setup or re-authentication; subsequent restarts use the stored OAuth `refresh_token`.

---

## Post-Install Options

Navigate to **Settings → Devices & Services → GE Home (SmartHQ) → Configure** to adjust integration options:

### 1. Device Identifier (`device_identifier`)

Controls how entity `unique_id`s and friendly names are derived:

| Mode | Primary | Fallback | Default For |
| :--- | :--- | :--- | :--- |
| `serial_or_mac` | Serial number | MAC address | Existing installations (migrated from v3) |
| `mac_or_serial` | MAC address | Serial number | New installations |

The identifier is chosen once per appliance and then kept, so a serial number that is missing at startup does not change existing entities. Changing the mode chooses it again.

With `serial_or_mac`, an appliance that has no serial number when the identifier is chosen keeps using its MAC address. To move it to its serial number later, switch to `mac_or_serial`, save, and switch back while the appliance is online.

> **Important:** Changing `device_identifier` reloads the integration and recomputes all entity `unique_id`s and friendly names. Dashboards and automations referencing old `entity_id`s may need updating, and orphaned entities may need to be removed manually from the entity registry.

### 2. Preferred Oven Mode (`preferred_oven_mode`)

Sets your preferred cooking mode for oven `climate` / cooking entities so it appears first (after `off`) in the operation mode list. Leave blank to keep the default appliance order.

---

## Re-Authentication

If your SmartHQ password changes or your OAuth refresh token is revoked, Home Assistant automatically surfaces a **Re-authenticate** prompt for the integration (including MFA verification if required).

---

## Removing the Integration

To cleanly remove `ha_gehome`:

1. Go to **Settings → Devices & Services → GE Home (SmartHQ)**.
2. Open the three-dot menu (**⋮**) on the config entry and select **Delete**.
3. If installed via HACS and no longer needed, remove **GE Home (SmartHQ)** from **HACS → Integrations** (or delete `custom_components/ge_home` if installed manually) and restart Home Assistant.
