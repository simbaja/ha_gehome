"""Constants for the gehome integration."""

DOMAIN = "ge_home"

EVENT_ALL_APPLIANCES_READY = 'all_appliances_ready'
EVENT_GE_HOME_NOTIFICATION = "ge_home_notification"
EVENT_GE_HOME_COMMAND_RESPONSE = "ge_home_command_response"
CONNECTION_NOTIFICATION_ID = "ge_home_connection"
CONFIG_FLOW_VERSION = 5

# Device identifier options (used for entity unique_ids and friendly names)
CONF_DEVICE_IDENTIFIER = "device_identifier"
CONF_PREFERRED_OVEN_MODE = "preferred_oven_mode"
CONF_USE_LEGACY_NAMING = "use_legacy_naming"
DEVICE_IDENTIFIER_SERIAL_OR_MAC = "serial_or_mac"
DEVICE_IDENTIFIER_MAC_OR_SERIAL = "mac_or_serial"
# Existing installs keep the historical serial-first behavior; new installs
# default to the more stable MAC-first behavior.
DEFAULT_DEVICE_IDENTIFIER_EXISTING = DEVICE_IDENTIFIER_SERIAL_OR_MAC
DEFAULT_DEVICE_IDENTIFIER_NEW = DEVICE_IDENTIFIER_MAC_OR_SERIAL
# Existing installs keep legacy entity naming (entity_identifier prefix);
# new installs default to HA native has_entity_name behavior.
DEFAULT_USE_LEGACY_NAMING_EXISTING = True
DEFAULT_USE_LEGACY_NAMING_NEW = False

CONF_REFRESH_TOKEN = "refresh_token"
# Identifier each appliance's entities were created with, keyed by MAC address:
# {mac: {"mode": <device identifier mode>, "identifier": <serial or MAC>}}
CONF_ENTITY_IDENTIFIERS = "entity_identifiers"

HA_REFRESH_INTERVAL = 60
STATE_UPDATE_INTERVAL = 30
CLIENT_START_TIMEOUT = 30
INITIAL_UPDATE_TIMEOUT = 10
VALIDATE_DATA_TIMEOUT = 10

MIN_RETRY_DELAY = 15
MAX_RETRY_DELAY = 1800
RECONNECT_JITTER = 0.2
PERSISTENT_RETRY_LOG_INTERVAL = 300
RETRY_OFFLINE_COUNT = 5
NOTIFY_AFTER_RETRIES = 5

SERVICE_SET_TIMER = "set_timer"
SERVICE_CLEAR_TIMER = "clear_timer"
SERVICE_SET_INT_VALUE = "set_int_value"
