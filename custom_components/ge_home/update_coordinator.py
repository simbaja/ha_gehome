"""Data update coordinator for GE Home (SmartHQ) Appliances"""

import asyncio
from collections.abc import Callable, Iterable
from contextlib import suppress
import logging
import random
import time
from typing import Any, cast

from gehomesdk import (
    EVENT_APPLIANCE_INITIAL_UPDATE,
    EVENT_APPLIANCE_NOTIFICATION_RECEIVED,
    EVENT_APPLIANCE_UPDATE_RECEIVED,
    EVENT_COMMAND_RESPONSE,
    EVENT_CONNECTED,
    EVENT_DISCONNECTED,
    EVENT_GOT_APPLIANCE_LIST,
    EVENT_TOKEN_REFRESHED,
    ErdApplianceType,
    ErdCode,
    ErdCodeType,
    GeAppliance,
    GeAuthFailedError,
    GeAuthTermsRequiredError,
    GeClientState,
    GeGeneralServerError,
    GeNotAuthenticatedError,
    GeWebsocketClient,
    UrlRedactingFilter,
    redact_identifier,
    redact_payload,
)
from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_REGION, CONF_USERNAME
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util.ssl import get_default_context

from .const import *
from .devices import ApplianceApi, get_appliance_api_type
from .devices.base import is_valid_serial
from .exceptions import HaAuthError, HaCannotConnect

PLATFORMS = [
    "binary_sensor", 
    "sensor", 
    "switch", 
    "water_heater", 
    "select", 
    "climate", 
    "fan",
    "light", 
    "button", 
    "number",
    "humidifier",
    "event",
    "valve",
]
_LOGGER = logging.getLogger(__name__)
_URL_REDACTING_FILTER = UrlRedactingFilter()


def install_log_redaction_filters() -> None:
    """Attach URL query-string redaction filter to SDK and websocket loggers."""
    for logger_name in (
        "gehomesdk",
        "gehomesdk.clients.async_login_flows",
        "gehomesdk.clients.base_client",
        "gehomesdk.clients.websocket_client",
        "websockets",
        "websockets.client",
    ):
        logger = logging.getLogger(logger_name)
        if _URL_REDACTING_FILTER not in logger.filters:
            logger.addFilter(_URL_REDACTING_FILTER)

type GeHomeConfigEntry = ConfigEntry[GeHomeUpdateCoordinator]

class GeHomeUpdateCoordinator(DataUpdateCoordinator):
    """Define a wrapper class to update GE Home data."""

    def __init__(self, hass: HomeAssistant, config_entry: ConfigEntry) -> None:
        """Set up the GeHomeUpdateCoordinator class."""
        super().__init__(hass, _LOGGER, name=DOMAIN)

        self._client : GeWebsocketClient | None = None
        self._config_entry = config_entry
        self._username = config_entry.data[CONF_USERNAME]
        self._password = config_entry.data[CONF_PASSWORD]
        self._region = config_entry.data[CONF_REGION]
        # Present for MFA (and all newly-configured) accounts. When set, the SDK
        # authenticates via the OAuth refresh token instead of the password login,
        # avoiding re-triggering the MFA email challenge on every reconnect.
        self._refresh_token: str | None = config_entry.data.get(CONF_REFRESH_TOKEN)
        self._appliance_apis: dict[str, ApplianceApi] = {}
        self._signal_remove_callbacks: list[Callable[[], None]] = []
        self._got_roster = False
        self._init_done = False
        self._all_initial_updates_received = asyncio.Event()

        self._updater_task: asyncio.Task[None] | None = None
        self._reconnect_task: asyncio.Task[None] | None = None
        self._last_persistent_log: float = 0.0
        self._retry_count: int = 0
        self._last_ha_refresh: float = 0.0
        self._was_unavailable: bool = False

        self._reset_sync_state()
        install_log_redaction_filters()

    #region Public Properties

    @property
    def appliances(self) -> Iterable[GeAppliance]:
        if self._client is None:
            return []

        return self._client.appliances.values()

    @property
    def appliance_apis(self) -> dict[str, ApplianceApi]:
        return self._appliance_apis
    
    @property
    def all_appliances_updated(self) -> bool:
        """True if all appliances have had an initial update."""
        return all([a.initialized for a in self.appliances])

    @property
    def signal_ready(self) -> str:
        """Event specific per entry to signal readiness"""
        return f"{DOMAIN}-ready-{self._config_entry.entry_id}"

    @property
    def device_identifier_mode(self) -> str:
        """The configured device identifier mode for entity unique_ids/names.

        Falls back to the historical serial-first behavior for entries that
        predate the option (e.g. before migration completes)."""
        return self._config_entry.options.get(
            CONF_DEVICE_IDENTIFIER, DEFAULT_DEVICE_IDENTIFIER_EXISTING
        )

    @property
    def preferred_oven_mode(self) -> str | None:
        """Preferred cooking mode for oven entities, if configured."""
        return self._config_entry.options.get(CONF_PREFERRED_OVEN_MODE) or None

    @property
    def use_legacy_naming(self) -> bool:
        """Return True if entity names should use the legacy device identifier prefix."""
        return bool(
            self._config_entry.options.get(
                CONF_USE_LEGACY_NAMING, DEFAULT_USE_LEGACY_NAMING_NEW
            )
        )

    @property
    def initialized(self) -> bool:
        return self._init_done

    @property
    def retry_count(self) -> int:
        """Return the current reconnect retry count."""
        return self._retry_count

    @property
    def online(self) -> bool:
        """
        Indicates whether the services is online. If it's retried several times, it's assumed
        that it's offline for some reason
        """
        return self.connected or self._retry_count <= RETRY_OFFLINE_COUNT

    @property
    def connected(self) -> bool:
        """
        Indicates whether the coordinator is connected
        """
        return self._client is not None and self._client.connected
    
    @property
    def available(self) -> bool:
        """
        Indicates whether the coordinator is available
        """
        return self._client is not None and self._client.available
    
    #endregion

    #region Public Methods

    def add_signal_remove_callback(self, cb: Callable[[], None]) -> None:
        self._signal_remove_callbacks.append(cb)

    async def async_setup(self) -> bool:
        """Setup a new coordinator"""
        _LOGGER.debug("Setting up the coordinator")

        await self.hass.config_entries.async_forward_entry_setups(
            self._config_entry, PLATFORMS
        )

        try:
            await self._async_start_client()
        except (GeNotAuthenticatedError, GeAuthFailedError):
            raise HaAuthError("Authentication failure")
        except GeGeneralServerError:
            raise HaCannotConnect("Cannot connect (server error)")
        except Exception as exc:
            raise HaCannotConnect("Unknown connection failure") from exc

        return True

    async def async_reset(self) -> bool:
        """Resets the coordinator."""
        _LOGGER.debug("Resetting the coordinator")

        # stop the client
        await self._async_stop_client()
        
        # remove all the callbacks for this coordinator
        for c in self._signal_remove_callbacks:
            c()
        self._signal_remove_callbacks.clear()
        
        # clear the appliances (moved from _reset_sync_state to ensure proper cleanup on unload)
        self._appliance_apis.clear()

        # cancel the notification
        try:
            persistent_notification.async_dismiss(self.hass, CONNECTION_NOTIFICATION_ID)
        except Exception:
            pass

        # unload
        unload_ok = await self.hass.config_entries.async_unload_platforms(
            self._config_entry, PLATFORMS
        )
        return unload_ok

    @callback
    def shutdown(self, event: Event) -> None:
        """
        Close the connection on shutdown.
        Used as an argument to EventBus.async_listen_once.
        """
        _LOGGER.info("ge_home shutting down")

        #stop the client and existing background tasks
        self.hass.loop.create_task(self._async_stop_client())

    #endregion    
                  
    #region Internal Methods

    #region Initialization/Reset/Shutdown

    def _create_ge_client(
        self, event_loop: asyncio.AbstractEventLoop | None
    ) -> GeWebsocketClient:
        """
        Create a new GeClient object with some helpful callbacks.

        :param event_loop: Event loop
        :return: GeWebsocketClient
        """
        client = GeWebsocketClient(
            self._username,
            self._password,
            self._region,
            event_loop=event_loop,
            ssl_context=get_default_context(),
            refresh_token=self._refresh_token,
        )
        client.add_event_handler(EVENT_APPLIANCE_INITIAL_UPDATE, self._on_device_initial_update)
        client.add_event_handler(EVENT_APPLIANCE_UPDATE_RECEIVED, self._on_device_update)
        client.add_event_handler(EVENT_APPLIANCE_NOTIFICATION_RECEIVED, self._on_appliance_notification)
        client.add_event_handler(EVENT_COMMAND_RESPONSE, self._on_command_response)
        client.add_event_handler(EVENT_GOT_APPLIANCE_LIST, self._on_appliance_list)
        client.add_event_handler(EVENT_DISCONNECTED, self._on_disconnect)
        client.add_event_handler(EVENT_CONNECTED, self._on_connect)
        client.add_event_handler(EVENT_TOKEN_REFRESHED, self._on_token_refreshed)
        return client
    
    async def _async_start_client(self) -> None:
        """
        Tear down old client if present, reset state, and create & start a fresh client.
        """

        # Teardown old client if present
        await self._async_stop_client()

        # Create new client and start it
        try:
            client = self._create_ge_client(event_loop=self.hass.loop)
            session = async_get_clientsession(self.hass)
            await client.async_get_credentials(session)
            self._persist_refresh_token(client.refresh_token)
            self._client = client
        except Exception as err:
            _LOGGER.error(f"could not start the client: {err}")
            self._client = None
            raise

        # Start the client run loop
        self.hass.loop.create_task(self._client.async_run_client())
        _LOGGER.debug("Scheduled the client for execution.")

    def _persist_refresh_token(self, token: str | None) -> None:
        """Save a rotated refresh token back to the config entry."""
        if not token or token == self._refresh_token:
            return
        _LOGGER.debug("Persisting rotated GE Home refresh token")
        self._refresh_token = token
        self._update_entry_data(CONF_REFRESH_TOKEN, token)

    def _update_entry_data(self, key: str, value: object) -> None:
        """Store a single value in the config entry data, keeping the rest."""
        data = dict(self._config_entry.data)
        data[key] = value
        self.hass.config_entries.async_update_entry(self._config_entry, data=data)

    async def _async_stop_client(self):
        """ Teardown the client if it exists """
        if self._client:
            # The SDK rotates the refresh token during its own internal reconnects;
            # capture the latest value before we discard the client.
            if self._refresh_token:
                try:
                    self._persist_refresh_token(self._client.refresh_token)
                except Exception:
                    _LOGGER.debug("Could not persist rotated refresh token", exc_info=True)
            try:
                self._client.clear_event_handlers()
                await self._client.disconnect()
            except Exception as err:
                _LOGGER.warning("Error disconnecting client: %s", err)
            finally:
                self._client = None

        # Reset asynchronous and synchronous states
        await self._async_reset_state()
        self._reset_sync_state()
        install_log_redaction_filters()

    def _reset_sync_state(self):
        """ Reset synchronous state """

        # clear the appliances
        # self._appliance_apis.clear() # MOVED to async_reset to allow for persistence across reconnections

        # reset the initialization
        self._all_initial_updates_received.clear()

        # Some record keeping to let us know when we can start generating entities
        self._got_roster = False
        self._init_done = False
        self._retry_count = 0

    async def _async_reset_state(self):
        """ Reset asynchronous state """

        await self._stop_periodic_updates()
        await self._stop_reconnect_worker()

    #endregion

    #region Reconnection Lifecycle

    async def _ensure_client_running(self) -> None:
        if self._client is None or self._client.state == GeClientState.DISCONNECTED:
            _LOGGER.debug("Client missing or disconnected, starting new client")
            await self._async_start_client()

    async def _start_reconnect_worker(self) -> None:
        if self._reconnect_task and not self._reconnect_task.done():
            return
        self._reconnect_task = self.hass.loop.create_task(self._reconnect_worker())

    async def _stop_reconnect_worker(self) -> None:
        self._retry_count = 0
        self._last_persistent_log = 0.0
        if self._reconnect_task:
            self._reconnect_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._reconnect_task
            self._reconnect_task = None
        try:
            persistent_notification.async_dismiss(self.hass, CONNECTION_NOTIFICATION_ID)
        except Exception:
            pass            

    async def _reconnect_worker(self) -> None:
        _LOGGER.debug("Reconnect worker started")
        try:
            while True:
                if self._client and self._client.state != GeClientState.DISCONNECTED:
                    _LOGGER.debug("Client no longer disconnected, exiting worker")
                    return

                self._retry_count += 1
                self._update_availability_logging()
                sleep_time = self._get_retry_delay()

                _LOGGER.info(f"Retrying in {sleep_time:.1f}s (attempt {self._retry_count})")
                await asyncio.sleep(sleep_time)

                if self._client and self._client.state != GeClientState.DISCONNECTED:
                    _LOGGER.debug("Client became healthy before retry, exiting")
                    return

                try:
                    await self._async_start_client()
                except (GeNotAuthenticatedError, GeAuthFailedError) as err:
                    self._handle_auth_error(err)
                    return
                except Exception as err:
                    _LOGGER.debug("Reconnect attempt %s failed: %s", self._retry_count, err)

                if self._client and self._client.state != GeClientState.DISCONNECTED:
                    return

                if self._retry_count >= NOTIFY_AFTER_RETRIES:
                    self._show_notification_once_per_interval(
                        title="GE Home: connection issues",
                        message=f"Unable to connect after {self._retry_count} attempts. Will continue retrying automatically.",
                        interval=PERSISTENT_RETRY_LOG_INTERVAL,
                    )
                await self._throttled_refresh_ha_state()
        except asyncio.CancelledError:
            _LOGGER.debug("Reconnect worker cancelled, ignoring.")
        finally:
            if self._reconnect_task and self._reconnect_task.done():
                self._reconnect_task = None

    def _get_retry_delay(self) -> float:
        delay = float(min(MIN_RETRY_DELAY * (2 ** self._retry_count), MAX_RETRY_DELAY))
        jitter = delay * RECONNECT_JITTER * (random.random() * 2 - 1)
        return delay + jitter

    #endregion

    #region Persistent Notifications

    def _create_repair_issue(self, issue_key: str) -> None:
        """Register an actionable Home Assistant repair issue for this entry."""
        try:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                f"{issue_key}_{self._config_entry.entry_id}",
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key=issue_key,
                translation_placeholders={"username": self._username},
            )
        except Exception:
            _LOGGER.debug("Failed to create repair issue %s", issue_key, exc_info=True)

    def _clear_repair_issues(self) -> None:
        """Clear any resolved repair issues for this entry once connected."""
        for issue_key in ("auth_failed", "terms_required"):
            try:
                ir.async_delete_issue(
                    self.hass, DOMAIN, f"{issue_key}_{self._config_entry.entry_id}"
                )
            except Exception:
                _LOGGER.debug("Failed to delete repair issue %s", issue_key, exc_info=True)

    def _show_persistent_notification(self, message: str, title: str = "GE Home Connection"):
        try:
            persistent_notification.async_create(self.hass, message, title, notification_id=CONNECTION_NOTIFICATION_ID)
        except Exception:
            _LOGGER.exception("Failed to create persistent notification")

    def _show_notification_once_per_interval(self, title: str, message: str, interval: int = 300):
        now = time.time()
        if now - self._last_persistent_log > interval:
            self._last_persistent_log = now
            self._show_persistent_notification(message, title)    

    #endregion

    #region Client Event Handlers

    async def _on_device_update(self, data: tuple[GeAppliance, dict[ErdCodeType, Any]]):
        """Let HA know there's new state."""
        self.last_update_success = True
        appliance, update_data = data

        self._dump_appliance(appliance, update_data)
        
        if not self._is_appliance_valid(appliance):
            _LOGGER.debug(f"on_device_update: skipping invalid appliance {appliance.mac_addr}")
            return

        self._ensure_appliance_available(appliance)

        try:
            api = self.appliance_apis[appliance.mac_addr]
        except KeyError:
            _LOGGER.info(f"Adding appliance {appliance.mac_addr} from state update.")
            api = self._maybe_add_appliance_api(appliance)
            if self._init_done:
                self._async_dispatch_appliances_ready([api])
        
        self._update_entity_state(api.entities)

    async def _on_appliance_list(self, _: object) -> None:
        """When we get an appliance list, mark it and maybe trigger all ready."""

        _LOGGER.debug("Got roster update")
        self.last_update_success = True
        if not self._got_roster:
            self._got_roster = True

        try:
            await asyncio.wait_for(self._all_initial_updates_received.wait(), timeout=INITIAL_UPDATE_TIMEOUT)
        except TimeoutError:
            _LOGGER.warning("Timeout waiting for initial appliance updates")
        finally:
            # Remove stale devices/entities after everything is ready
            await self._async_remove_stale_devices()

            # Trigger all-ready signal            
            await self._async_maybe_trigger_all_ready(True)

    async def _on_device_initial_update(self, appliance: GeAppliance):
        """When an appliance first becomes ready, let the system know and schedule periodic updates."""

        self._dump_appliance(appliance)

        if not self._is_appliance_valid(appliance):
            _LOGGER.debug(f"on_device_initial_update: skipping invalid appliance {appliance.mac_addr}")
            return

        _LOGGER.debug(f"Got initial update for {appliance.mac_addr}")

        self.last_update_success = True
        self._ensure_appliance_available(appliance)
        api = self._maybe_add_appliance_api(appliance)
        if self._init_done:
            self._async_dispatch_appliances_ready([api])
        await self._async_maybe_trigger_all_ready()
        await self._start_periodic_updates()

    def _update_availability_logging(self) -> None:
        """Log once on online/unavailable transitions without spamming retries."""
        if not self.online and not self._was_unavailable:
            self._was_unavailable = True
            _LOGGER.warning(
                "GE Home SmartHQ connection is unavailable; entities are marked unavailable while reconnecting"
            )
        elif self.online and self._was_unavailable:
            self._was_unavailable = False
            _LOGGER.info(
                "GE Home SmartHQ connection restored; entities are available again"
            )

    def _handle_auth_error(self, err: Exception) -> bool:
        """Surface HA repair issues and reauth flow for fatal auth errors.

        Returns True if the error was a fatal auth error that was handled.
        """
        if isinstance(err, GeAuthTermsRequiredError):
            self._create_repair_issue("terms_required")
            self._show_persistent_notification(
                "Terms of service acceptance required: please accept the SmartHQ terms in the SmartHQ app and reload."
            )
            return True
        if isinstance(err, (GeNotAuthenticatedError, GeAuthFailedError)):
            # Refresh token is no longer valid (revoked / password change /
            # MFA re-required). Surface HA's reauth flow so the user can
            # re-authenticate (and complete MFA) instead of silently retrying.
            self._create_repair_issue("auth_failed")
            self._show_persistent_notification(
                "Authentication failure: please re-authenticate the GE Home integration."
            )
            try:
                self._config_entry.async_start_reauth(self.hass)
            except Exception:
                _LOGGER.debug("Could not start reauth flow", exc_info=True)
            return True
        return False

    async def _on_token_refreshed(self, token: str | None) -> None:
        """Persist rotated refresh token immediately when the SDK refreshes it."""
        self._persist_refresh_token(token)

    async def _on_disconnect(self, _: object) -> None:
        """Handle disconnection."""
        self.last_update_success = False
        self._update_availability_logging()
        last_error = self._client.last_error if self._client is not None else None
        if last_error is not None and self._handle_auth_error(last_error):
            _LOGGER.warning(
                "Client disconnected due to fatal authentication error (%s); skipping reconnect",
                type(last_error).__name__,
            )
            return
        _LOGGER.debug("Client has been disconnected, starting reconnection attempts.")
        await self._start_reconnect_worker()

    async def _on_connect(self, _: object) -> None:
        """Set state upon connection."""
        self.last_update_success = True
        await self._stop_reconnect_worker()
        self._clear_repair_issues()
        self._update_availability_logging()

    def _get_device_id(self, mac_addr: str) -> str | None:
        """Look up the Home Assistant device registry ID for an appliance MAC."""
        try:
            device = dr.async_get(self.hass).async_get_device(
                identifiers={(DOMAIN, mac_addr)}
            )
            return device.id if device is not None else None
        except Exception:
            return None

    def _dispatch_appliance_event(
        self,
        mac_addr: str | None,
        event_type: str,
        attributes: dict[str, Any] | None = None,
        *,
        event_time: str | None = None,
        active: bool = True,
    ) -> None:
        """Forward a normalized event to the appliance's GeApplianceEvent entity."""
        if not mac_addr:
            return
        api = self.appliance_apis.get(mac_addr)
        if api is None:
            return
        from .entities import GeApplianceEvent

        for entity in api.entities:
            if isinstance(entity, GeApplianceEvent):
                entity.handle_appliance_event(
                    event_type,
                    attributes,
                    event_time=event_time,
                    active=active,
                )

    async def _on_appliance_notification(
        self, data: tuple[GeAppliance | None, Any] | list[Any]
    ) -> None:
        """Handle incoming SmartHQ appliance push alerts and notification history."""
        if len(data) < 2:
            return
        appliance: GeAppliance | None = data[0]
        raw_payload: Any = data[1]
        if not isinstance(raw_payload, dict):
            return
        payload = cast(dict[str, Any], raw_payload)

        from .entities import normalize_alert_event_type

        mac_addr = appliance.mac_addr if appliance is not None else None
        if not mac_addr:
            payload_item = payload.get("item")
            raw_mac = payload.get("applianceId") or (
                cast(dict[str, Any], payload_item).get("applianceId")
                if isinstance(payload_item, dict)
                else None
            )
            if isinstance(raw_mac, str) and raw_mac:
                mac_addr = raw_mac.upper()

        appliance_type = (
            appliance.appliance_type.name
            if appliance is not None and appliance.appliance_type is not None
            else None
        )
        device_id = self._get_device_id(mac_addr) if mac_addr else None

        # Message-history responses wrap individual notifications in an "items" list.
        raw_items = payload.get("items")
        entries: list[dict[str, Any]] = (
            [cast(dict[str, Any], item) for item in cast(list[object], raw_items) if isinstance(item, dict)]
            if isinstance(raw_items, list)
            else [payload]
        )

        for entry in entries:
            kind = str(entry.get("kind") or payload.get("kind") or "")
            item = entry.get("item")
            body = entry.get("body")
            detail: dict[str, Any] = (
                cast(dict[str, Any], item)
                if isinstance(item, dict)
                else (cast(dict[str, Any], body) if isinstance(body, dict) else entry)
            )
            raw_alert_type = detail.get("alertType") or detail.get("type")
            if isinstance(raw_alert_type, str) and raw_alert_type.strip():
                event_type = normalize_alert_event_type(raw_alert_type)
            elif "alert" in kind.lower():
                event_type = "alert"
            elif "message" in kind.lower():
                event_type = "message"
            else:
                event_type = "notification"

            active = not ("clear" in kind.lower() or detail.get("cleared") is True)
            raw_time = (
                detail.get("lastAlertTime")
                or detail.get("timestamp")
                or detail.get("time")
                or entry.get("timestamp")
            )
            event_time = raw_time if isinstance(raw_time, str) else None
            message = detail.get("message") or detail.get("title")
            safe_detail = redact_payload(detail)

            bus_data: dict[str, Any] = {
                "device_id": device_id,
                "mac_addr": mac_addr,
                "appliance_type": appliance_type,
                "event_type": event_type,
                "active": active,
                "data": safe_detail,
            }
            if isinstance(raw_alert_type, str) and raw_alert_type:
                bus_data["alert_type"] = raw_alert_type
            if event_time:
                bus_data["alert_time"] = event_time
            if isinstance(message, str) and message:
                bus_data["message"] = message

            self.hass.bus.async_fire(EVENT_GE_HOME_NOTIFICATION, bus_data)

            entity_attrs: dict[str, Any] = {}
            if isinstance(raw_alert_type, str) and raw_alert_type:
                entity_attrs["alert_type"] = raw_alert_type
            if kind:
                entity_attrs["kind"] = kind
            if event_time:
                entity_attrs["alert_time"] = event_time
            if isinstance(message, str) and message:
                entity_attrs["message"] = message
            if isinstance(safe_detail, dict):
                entity_attrs["data"] = safe_detail

            self._dispatch_appliance_event(
                mac_addr,
                event_type,
                entity_attrs or None,
                event_time=event_time,
                active=active,
            )

    async def _on_command_response(
        self, data: tuple[GeAppliance | None, str, Any] | list[Any]
    ) -> None:
        """Handle SmartHQ command response events."""
        if len(data) < 3:
            return
        appliance: GeAppliance | None = data[0]
        cmd = str(data[1] or "")
        body: Any = data[2]
        mac_addr = appliance.mac_addr if appliance is not None else None
        appliance_type = (
            appliance.appliance_type.name
            if appliance is not None and appliance.appliance_type is not None
            else None
        )
        device_id = self._get_device_id(mac_addr) if mac_addr else None
        safe_body = redact_payload(body)

        self.hass.bus.async_fire(
            EVENT_GE_HOME_COMMAND_RESPONSE,
            {
                "device_id": device_id,
                "mac_addr": mac_addr,
                "appliance_type": appliance_type,
                "command": cmd,
                "data": safe_body,
            },
        )
        self._dispatch_appliance_event(
            mac_addr,
            "command_response",
            {"command": cmd, "data": safe_body},
        )

    #endregion  

    #region Appliance Management

    def _is_appliance_valid(self, appliance: GeAppliance) -> bool:
        return appliance.appliance_type is not None

    def _ensure_appliance_available(self, appliance: GeAppliance) -> None:
        """Treat successful SmartHQ state traffic as proof the appliance is online."""
        if appliance.available:
            return

        _LOGGER.info(
            "Marking appliance %s available after receiving a successful state update",
            appliance.mac_addr,
        )
        appliance.set_available()

    def _get_appliance_api(self, appliance: GeAppliance) -> ApplianceApi:
        try:
            model_number = appliance.get_erd_value(ErdCode.MODEL_NUMBER)
        except KeyError:
            model_number = None
        api_type = get_appliance_api_type(
            appliance.appliance_type or ErdApplianceType.UNKNOWN,
            model_number=model_number if isinstance(model_number, str) else None,
            known_properties=appliance.known_properties,
        )
        return api_type(self, appliance)

    def _resolve_entity_identifier(self, api: ApplianceApi) -> str:
        """Return the stable entity identifier for an appliance, storing it if new.

        SmartHQ can report an empty serial number at startup and the real one
        later, so deriving the identifier from the current values on every start
        can flip it between serial and MAC and duplicate every entity (#593).
        The first identifier used is stored in the config entry and kept until
        the user selects a different device identifier mode.

        Args:
            api: The appliance API, before its entities are built.

        Returns:
            The serial number or MAC address to use in unique_ids and names.
        """
        mac_addr = api.mac_addr
        mode = api.device_identifier_mode
        stored: dict[str, dict[str, str]] = self._config_entry.data.get(
            CONF_ENTITY_IDENTIFIERS, {}
        )
        record = stored.get(mac_addr)

        if record is not None and record["mode"] == mode:
            return record["identifier"]

        identifier = mac_addr
        if mode == DEVICE_IDENTIFIER_SERIAL_OR_MAC:
            # With no record (first start with this version), keep whatever the
            # existing entities use. After a mode change, switching identifiers
            # is what the user asked for.
            identifier = self._choose_serial_or_mac(api, keep_registered=record is None)
            if identifier == mac_addr:
                _LOGGER.info(
                    "Using the MAC address to identify entities of appliance %s",
                    redact_identifier(mac_addr),
                )

        self._update_entry_data(
            CONF_ENTITY_IDENTIFIERS,
            {**stored, mac_addr: {"mode": mode, "identifier": identifier}},
        )
        return identifier

    def _choose_serial_or_mac(self, api: ApplianceApi, *, keep_registered: bool) -> str:
        """Choose the identifier for an appliance in serial_or_mac mode.

        Args:
            api: The appliance API to look up.
            keep_registered: Whether the identifier already used by the
                appliance's registered entities takes priority.

        Returns:
            The serial number, or the MAC address if no serial is known or the
            registered entities use the MAC address.
        """
        mac_addr = api.mac_addr
        # Raises KeyError if the serial was not reported at all, which leaves the
        # appliance to be added by a later update instead of settling on the MAC.
        serial = api.serial_number if is_valid_serial(api.serial_number) else None

        device = next(
            (
                entry
                for entry in dr.async_entries_for_config_entry(
                    dr.async_get(self.hass), self._config_entry.entry_id
                )
                if (DOMAIN, mac_addr) in entry.identifiers
            ),
            None,
        )
        if device is None:
            return serial or mac_addr

        # The device registry can still have the serial from the previous run.
        if serial is None and is_valid_serial(device.serial_number):
            serial = device.serial_number
        if not keep_registered:
            return serial or mac_addr

        # unique_ids are "<identifier>" or "<identifier>_<suffix>", most of them
        # with the domain as a prefix. Disabled entities count as well, and so do
        # the entities on the appliance's child devices.
        device_ids = [
            device.id,
            *(
                child.id
                for child in dr.async_entries_for_parent_device(
                    dr.async_get(self.hass), device.id
                )
            ),
        ]
        registered = [
            entry.unique_id.removeprefix(f"{DOMAIN}_")
            for device_id in device_ids
            for entry in er.async_entries_for_device(
                er.async_get(self.hass), device_id, include_disabled_entities=True
            )
            if entry.platform == DOMAIN
        ]
        mac_suffixes = {
            uid.removeprefix(mac_addr)
            for uid in registered
            if f"{uid}_".startswith(f"{mac_addr}_")
        }
        if serial is None:
            # After an earlier switch to the MAC, the serial may only be left in
            # the unique_ids of the original entities. Only trust a value that
            # has the same entity under the MAC.
            for uid in registered:
                candidate, separator, suffix = uid.partition("_")
                if candidate != mac_addr and f"{separator}{suffix}" in mac_suffixes:
                    serial = candidate
                    break
        if serial is None:
            return mac_addr

        # If both are in use, the serial is the original. Only a few serial
        # entities are leftovers of a manual cleanup, and must not pull the
        # appliance back from the MAC.
        serial_count = sum(f"{uid}_".startswith(f"{serial}_") for uid in registered)
        return mac_addr if serial_count * 2 < len(mac_suffixes) else serial

    def _maybe_add_appliance_api(self, appliance: GeAppliance) -> ApplianceApi:
        mac_addr = appliance.mac_addr
        if mac_addr not in self.appliance_apis:
            _LOGGER.debug(f"Adding appliance api for appliance {mac_addr} ({appliance.appliance_type})")
            api = self._get_appliance_api(appliance)
            api.pin_entity_identifier(self._resolve_entity_identifier(api))
            api.register_device(self._config_entry.entry_id)
            api.build_entities_list()
            self.appliance_apis[mac_addr] = api
        else:
            _LOGGER.debug(f"Already have appliance {mac_addr} ({appliance.appliance_type}), switching reference.")
            # if we already have the API, switch out its appliance reference for this one
            api = self.appliance_apis[mac_addr]
            api.appliance = appliance
            api.build_entities_list()
        return api

    def _async_dispatch_appliances_ready(self, apis: list[ApplianceApi]) -> None:
        async_dispatcher_send(self.hass, self.signal_ready, apis)

    async def _async_maybe_trigger_all_ready(self, force: bool = False) -> None:
        """See if we're all ready to go, and if so, let the games begin."""
        if self._init_done:
            # Been here, done this            
            _LOGGER.debug("Already initialized, cannot trigger ready.")
            return
        
        if self._client is None:
            _LOGGER.warning("Client is already deallocated, cannot trigger ready.")
            return
                
        if force or (self._got_roster and self.all_appliances_updated):
            _LOGGER.debug("Ready to go, sending ready signal!")
            self._init_done = True
            self._all_initial_updates_received.set()

            await self._client.async_event(EVENT_ALL_APPLIANCES_READY, None)
            self._async_dispatch_appliances_ready(list(self.appliance_apis.values()))
            
    async def _async_remove_stale_devices(self):
        """Remove devices/entities from HA that no longer exist in the cloud."""
        if self._client is None:
            return

        # Device and entity registries
        device_registry = dr.async_get(self.hass)
        entity_registry = er.async_get(self.hass)

        # MAC addresses of all currently valid appliances
        # we need to look at the cloud list, not our internal list, as we may have stale entries in our internal list
        if self._client and self._client.appliances:
            valid_macs: set[str] = set(self._client.appliances.keys())
        else:
            valid_macs = set()

        # Remove stale appliance APIs from our internal list
        for mac in list(self._appliance_apis.keys()):
            if mac not in valid_macs:
                _LOGGER.info(f"Removing stale appliance API {mac}")
                self._appliance_apis.pop(mac)

        # Update current macs for HA registry cleanup
        current_macs = valid_macs

        # Loop through the devices of this config entry only. The registry keeps an
        # index per config entry, so this is a lookup, not a walk over every device in Home
        # Assistant. The old walk read the deprecated DeviceEntry.config_entries on each device
        # (and device_registry.devices.values()); every read runs HA's frame reporter, which scans
        # sys.modules, and on a large instance that blocked the event loop for seconds at each
        # roster update. async_entries_for_config_entry returns a new list, so removing devices
        # inside the loop is safe.
        for device_entry in dr.async_entries_for_config_entry(
            device_registry, self._config_entry.entry_id
        ):
            # Extract mac_addresses (assumes identifiers contain ("ge_home", mac))
            device_mac = None
            for ident in device_entry.identifiers:
                if ident[0] == DOMAIN:  # DOMAIN = "ge_home"
                    device_mac = ident[1]
                    break

            if device_mac and device_mac not in current_macs:
                _LOGGER.info(f"Removing stale device {device_entry.name} ({device_mac}) from HA registry")

                # Remove all entities linked to this device (disabled ones included)
                for entity_entry in er.async_entries_for_device(
                    entity_registry, device_entry.id, include_disabled_entities=True
                ):
                    entity_registry.async_remove(entity_entry.entity_id)

                # Remove the device itself. Home Assistant removes its child
                # devices, and their entities, along with it.
                device_registry.async_remove_device(device_entry.id)            

    #endregion

    #region Background Updates

    async def _start_periodic_updates(self):

        if self._updater_task is not None and not self._updater_task.done():
            _LOGGER.debug("Polling already started, ignoring scheduling request.")
            return

        self._updater_task = self.hass.loop.create_task(self._request_periodic_updates())
        _LOGGER.debug("Scheduled background updater for execution.")

    async def _stop_periodic_updates(self) -> None:
        if self._updater_task:
            self._updater_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._updater_task
            self._updater_task = None        

    async def _request_periodic_updates(self):
        """Periodic update loop."""

        _LOGGER.debug("Start requesting periodic updates.")

        try:
            while self.connected:
                await asyncio.sleep(STATE_UPDATE_INTERVAL)

                if (self._client is None or not self.connected or not self._client.available):
                    _LOGGER.debug(
                        f"Connection issue, cannot get update ("
                        f"client: { self._client is None },"
                        f"connected: { self.connected },"
                        f"available: { self.available }"
                    )
                    continue

                for api in self.appliance_apis.values():
                    try:
                        _LOGGER.debug(f"Requesting update for {api.appliance.mac_addr}")
                        await api.appliance.async_request_update()
                    except Exception as err:
                        _LOGGER.debug(f"Poll update failed for [{api.appliance.mac_addr}]: {err}")

        except asyncio.CancelledError:
            # Normal exit when shutting down
            pass

        _LOGGER.debug("Stopped requesting periodic updates.")         

    #endregion

    #region State Updates

    async def _refresh_ha_state(self):
        """ Performs a full refresh of all appliances """
        entities = [
            entity for api in self.appliance_apis.values() for entity in api.entities
        ]

        self._update_entity_state(entities)

    def _update_entity_state(self, entities: list[Entity]):
        """ Performs a refresh of the state for a list of entities """

        from .entities import GeEntity
        for entity in entities:
            # if this is a GeEntity, check if it's been added
            #if not, don't try to refresh this entity
            if isinstance(entity, GeEntity):
                gee: GeEntity = entity
                if not gee.added:
                    _LOGGER.debug(f"Entity {entity} ({entity.unique_id}, {entity.entity_id}) not yet added, skipping update...")
                    continue
            if entity.enabled:
                try:
                    _LOGGER.debug(f"Refreshing state for {entity} ({entity.unique_id}, {entity.entity_id}), state: {entity.state}")
                    entity.async_write_ha_state()
                except Exception:
                    _LOGGER.warning(f"Could not refresh state for {entity} ({entity.unique_id}, {entity.entity_id}", exc_info=True)

    async def _throttled_refresh_ha_state(self):
        now = time.time()
        if now - self._last_ha_refresh > HA_REFRESH_INTERVAL:
            try:
                await self._refresh_ha_state()
            except Exception:
                _LOGGER.debug("Error refreshing HA state during reconnect", exc_info=True)
            finally:
                self._last_ha_refresh = now

    #endregion

    #region Debugging

    def _dump_appliance(self, appliance: GeAppliance, update_data: dict[ErdCodeType, Any] | None = None) -> None:
        if not _LOGGER.isEnabledFor(logging.DEBUG):
            return

        import pprint
        try:
            redacted_mac = redact_identifier(appliance.mac_addr)
            _LOGGER.debug("--- COMPREHENSIVE DUMP FOR APPLIANCE: %s ---", redacted_mac)
            appliance_data: dict[str, object] = dict(appliance.to_diagnostic_dict())

            # add the update data if available (redacting serial numbers)
            if update_data is not None:
                appliance_data["update_data"] = {
                    k: redact_identifier(v) if k == ErdCode.SERIAL_NUMBER and isinstance(v, str) else v
                    for k, v in update_data.items()
                }

            _LOGGER.debug(pprint.pformat(appliance_data))
            _LOGGER.debug("--- END OF COMPREHENSIVE DUMP ---")
        except Exception as e:
            _LOGGER.error("Could not dump appliance %s: %s", redact_identifier(appliance.mac_addr), e)

    #endregion

    #endregion
    
