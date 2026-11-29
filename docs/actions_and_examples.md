# Actions (Services) & Examples

`ha_gehome` registers three entity services targeting `ge_home` `sensor` entities (defined in `services.yaml` and registered in `async_setup`).

---

## Available Actions

### `ge_home.set_timer`

Sets a timer duration on a supported GE timer sensor entity.

| Field | Required | Type | Range / Notes |
| :--- | :--- | :--- | :--- |
| `entity_id` | Yes | `sensor` (`ge_home`) | Target timer sensor entity |
| `duration` | Yes | `integer` (minutes) | `1` to `360` (default UI slider: `30`) |

### `ge_home.clear_timer`

Clears an active timer (sets duration to zero) on a supported GE timer sensor entity.

| Field | Required | Type | Notes |
| :--- | :--- | :--- | :--- |
| `entity_id` | Yes | `sensor` (`ge_home`) | Target timer sensor entity |

### `ge_home.set_int_value`

Sets an integer value on a supported GE sensor entity (also usable with ERD enum values).

| Field | Required | Type | Range / Notes |
| :--- | :--- | :--- | :--- |
| `entity_id` | Yes | `sensor` (`ge_home`) | Target sensor entity |
| `value` | Yes | `integer` | `0` to `65535` |

---

## Automation Examples

### Set an Oven or Kitchen Timer

```yaml
action: ge_home.set_timer
target:
  entity_id: sensor.your_oven_kitchen_timer
data:
  duration: 45
```

### Clear a Timer When Idle

```yaml
action: ge_home.clear_timer
target:
  entity_id: sensor.your_oven_kitchen_timer
```

### Notify When Dishwasher Cycle Finishes

```yaml
alias: Dishwasher Finished Notification
triggers:
  - trigger: state
    entity_id: sensor.your_dishwasher_cycle_state
    to: "Completed"
actions:
  - action: notify.mobile_app_phone
    data:
      message: "The dishwasher cycle is complete."
```
