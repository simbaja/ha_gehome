"""Config flow for GE Home integration."""

import asyncio
import logging
from typing import Any

import aiohttp
from gehomesdk import (
    LOGIN_REGIONS,
    GeAuthFailedError,
    GeAuthTermsRequiredError,
    GeGeneralServerError,
    GeNotAuthenticatedError,
    GeSmartHqLogin,
)
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_REGION, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
import probatio as vol

from .const import (
    CONF_DEVICE_IDENTIFIER,
    CONF_ENTITY_IDENTIFIERS,
    CONF_PREFERRED_OVEN_MODE,
    CONF_REFRESH_TOKEN,
    CONF_USE_LEGACY_NAMING,
    CONFIG_FLOW_VERSION,
    DEFAULT_DEVICE_IDENTIFIER_EXISTING,
    DEFAULT_USE_LEGACY_NAMING_NEW,
    DEVICE_IDENTIFIER_MAC_OR_SERIAL,
    DEVICE_IDENTIFIER_SERIAL_OR_MAC,
    DOMAIN,
    VALIDATE_DATA_TIMEOUT,
)
from .exceptions import HaAuthError

_LOGGER = logging.getLogger(__name__)

CONF_MFA_CODE = "mfa_code"
CONF_MFA_RESEND = "resend_code"

def _normalize_username(username: object) -> str:
    """Trim whitespace and lowercase the username."""
    if not isinstance(username, str) or username.strip() == "":
        raise HaAuthError("Username is required")
    return username.strip().lower()


def _normalize_password(password: object) -> str:
    """Trim whitespace from password."""
    if not isinstance(password, str) or password.strip() == "":
        raise HaAuthError("Password is required")
    return password.strip()


def _normalize_region(region: object) -> str:
    """Ensure valid region."""
    if not isinstance(region, str) or region.upper() not in LOGIN_REGIONS:
        raise HaAuthError("Invalid region")
    return region.upper()


def _pick_mfa_method(methods: list[str]) -> str:
    """Prefer email (the only interactive method we currently drive)."""
    return "email" if "email" in methods else (methods[0] if methods else "email")


def _get_user_schema(user_input: dict[str, Any] | None = None) -> vol.Schema:
    """Return the user step schema, prefilled with previous input if available."""
    user_input = user_input or {}
    return vol.Schema(
        {
            vol.Required(CONF_USERNAME, default=str(user_input.get(CONF_USERNAME, ""))): str,
            vol.Required(CONF_PASSWORD, default=str(user_input.get(CONF_PASSWORD, ""))): str,
            vol.Required(CONF_REGION, default=str(user_input.get(CONF_REGION, ""))): vol.In(LOGIN_REGIONS.keys()),
        }
    )

class GeHomeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for GE Home."""

    VERSION = CONFIG_FLOW_VERSION

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> GeHomeOptionsFlow:
        """Get the options flow for this handler."""
        return GeHomeOptionsFlow()

    def __init__(self) -> None:
        self._login: GeSmartHqLogin | None = None
        self._session: aiohttp.ClientSession | None = None
        self._reauth_form_shown: bool = False
        self._pending: dict[str, str] = {}
        self._mfa_method: str = "email"
        self._last_error: str | None = None
        self._reauth_entry: config_entries.ConfigEntry | None = None
        self._reconfigure_entry: config_entries.ConfigEntry | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle the initial step."""
        if user_input:
            try:
                username = _normalize_username(user_input.get(CONF_USERNAME))
            except HaAuthError:
                return self.async_show_form(
                    step_id="user", data_schema=_get_user_schema(user_input),
                    errors={"base": "invalid_auth"})

            # test uniqueness and abort if not unique
            await self.async_set_unique_id(username)
            self._abort_if_unique_id_configured()

            return await self._async_start_login(user_input, step_id="user")

        return self.async_show_form(step_id="user", data_schema=_get_user_schema())

    async def async_step_reauth(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle re-auth if login is invalid (may require MFA)."""
        if self._reauth_entry is None:
            self._reauth_entry = self.hass.config_entries.async_get_entry(
                self.context.get("entry_id", "")
            )
        return await self._async_step_existing_entry(
            user_input, entry=self._reauth_entry, step_id="reauth"
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle user-initiated reconfiguration of credentials and region."""
        if self._reconfigure_entry is None:
            self._reconfigure_entry = self.hass.config_entries.async_get_entry(
                self.context.get("entry_id", "")
            )
        return await self._async_step_existing_entry(
            user_input, entry=self._reconfigure_entry, step_id="reconfigure"
        )

    async def _async_step_existing_entry(
        self,
        user_input: dict[str, Any] | None,
        *,
        entry: config_entries.ConfigEntry | None,
        step_id: str,
    ) -> ConfigFlowResult:
        """Render and process credential updates for reauth or reconfigure."""
        if user_input is None or not self._reauth_form_shown:
            self._reauth_form_shown = True
            prefill: dict[str, Any] = {}
            if entry:
                prefill = {
                    CONF_USERNAME: entry.data.get(CONF_USERNAME, ""),
                    CONF_REGION: entry.data.get(CONF_REGION, ""),
                }
            return self.async_show_form(
                step_id=step_id, data_schema=_get_user_schema(prefill)
            )

        return await self._async_start_login(user_input, step_id=step_id)

    async def async_step_mfa(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Prompt for the one-time verification code."""
        errors: dict[str, str] = {}

        if user_input is not None:
            if user_input.get(CONF_MFA_RESEND):
                errors = await self._async_resend_code()
            else:
                code = str(user_input.get(CONF_MFA_CODE, "")).strip()
                if not code:
                    errors["base"] = "invalid_mfa_code"
                else:
                    result = await self._async_submit_mfa(code)
                    if result is not None:
                        return result
                    errors["base"] = self._last_error or "invalid_mfa_code"

        return self.async_show_form(
            step_id="mfa",
            data_schema=vol.Schema({
                vol.Optional(CONF_MFA_CODE, default=""): str,
                vol.Optional(CONF_MFA_RESEND, default=False): bool,
            }),
            errors=errors,
        )

    # region internals

    async def _async_start_login(self, user_input: dict[str, Any], *, step_id: str) -> ConfigFlowResult:
        """Submit credentials; either finish, branch to MFA, or show an error."""
        errors: dict[str, str] = {}
        try:
            username = _normalize_username(user_input.get(CONF_USERNAME))
            password = _normalize_password(user_input.get(CONF_PASSWORD))
            region = _normalize_region(user_input.get(CONF_REGION))
        except HaAuthError:
            return self.async_show_form(
                step_id=step_id, data_schema=_get_user_schema(user_input),
                errors={"base": "invalid_auth"})

        # Use a session with its own cookie jar. The login is a multi-step,
        # cookie-backed exchange; on Home Assistant's shared session any other
        # SmartHQ login (the entry's reconnect, another flow, leftovers from an
        # earlier attempt) shares and can replace those cookies mid-challenge.
        if self._session is None:
            self._session = async_create_clientsession(self.hass)
        self._session.cookie_jar.clear()
        self._login = GeSmartHqLogin(self._session)
        self._pending = {CONF_USERNAME: username, CONF_PASSWORD: password, CONF_REGION: region}

        try:
            async with asyncio.timeout(VALIDATE_DATA_TIMEOUT):
                result = await self._login.async_login(username, password, region)
        except (TimeoutError, aiohttp.ClientError):
            errors["base"] = "cannot_connect"
        except GeAuthTermsRequiredError:
            errors["base"] = "terms_required"
        except (GeAuthFailedError, GeNotAuthenticatedError) as err:
            _LOGGER.warning("SmartHQ login failed: %s: %s", type(err).__name__, err)
            errors["base"] = "invalid_auth"
        except GeGeneralServerError:
            errors["base"] = "cannot_connect"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error during login for %s", username)
            errors["base"] = "unknown"
        else:
            if result.mfa_required:
                self._mfa_method = _pick_mfa_method(result.mfa_methods)
                send_errors = await self._async_resend_code()
                if send_errors:
                    return self.async_show_form(
                        step_id=step_id, data_schema=_get_user_schema(user_input),
                        errors=send_errors)
                return await self.async_step_mfa()
            return self._async_finish(result.token)

        return self.async_show_form(
            step_id=step_id, data_schema=_get_user_schema(user_input), errors=errors)

    async def _async_resend_code(self) -> dict[str, str]:
        """(Re)send the verification code. Returns an errors dict (empty on success)."""
        if not self._login:
            return {"base": "unknown"}
        try:
            async with asyncio.timeout(VALIDATE_DATA_TIMEOUT):
                await self._login.async_send_code(self._mfa_method)
        except (TimeoutError, aiohttp.ClientError):
            return {"base": "cannot_connect"}
        except GeGeneralServerError:
            return {"base": "cannot_connect"}
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Error sending MFA code")
            return {"base": "unknown"}
        return {}

    async def _async_submit_mfa(self, code: str) -> ConfigFlowResult | None:
        """Submit the code. Returns a flow result on success, else None."""
        self._last_error = None
        if not self._login:
            self._last_error = "unknown"
            return None
        try:
            async with asyncio.timeout(VALIDATE_DATA_TIMEOUT):
                token = await self._login.async_submit_code(code)
        except (TimeoutError, aiohttp.ClientError):
            self._last_error = "cannot_connect"
            return None
        except GeGeneralServerError:
            self._last_error = "cannot_connect"
            return None
        except (GeAuthFailedError, GeNotAuthenticatedError) as err:
            # Not only a wrong code ends up here; log what actually failed.
            _LOGGER.warning(
                "SmartHQ verification step failed: %s: %s", type(err).__name__, err)
            self._last_error = "invalid_mfa_code"
            return None
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error verifying MFA code")
            self._last_error = "unknown"
            return None
        return self._async_finish(token)

    def _async_finish(self, token: dict[str, Any] | None) -> ConfigFlowResult:
        """Persist credentials (incl. refresh token) and create/update the entry."""
        data: dict[str, Any] = dict(self._pending)
        refresh_token = (token or {}).get("refresh_token")
        if refresh_token:
            data[CONF_REFRESH_TOKEN] = str(refresh_token)
        else:
            _LOGGER.warning("No refresh token returned; reconnects may require re-auth")

        if target_entry := (self._reauth_entry or self._reconfigure_entry):
            # New credentials replace the entry data, but entity unique_ids
            # must survive a re-authentication.
            if identifiers := target_entry.data.get(CONF_ENTITY_IDENTIFIERS):
                data[CONF_ENTITY_IDENTIFIERS] = identifiers
            reason = (
                "reauth_successful"
                if self._reauth_entry is not None
                else "reconfigure_successful"
            )
            return self.async_update_reload_and_abort(
                target_entry,
                title=self._pending[CONF_USERNAME],
                data=data,
                reason=reason,
            )

        return self.async_create_entry(
            title=self._pending[CONF_USERNAME],
            data=data,
            options={CONF_USE_LEGACY_NAMING: DEFAULT_USE_LEGACY_NAMING_NEW},
        )

    # endregion


class GeHomeOptionsFlow(config_entries.OptionsFlowWithReload):
    """Handle options for GE Home (post-install configuration)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the device identifier option."""
        if user_input is not None:
            data = dict(user_input)
            if not data.get(CONF_PREFERRED_OVEN_MODE):
                data[CONF_PREFERRED_OVEN_MODE] = ""
            return self.async_create_entry(title="", data=data)

        current = self.config_entry.options.get(
            CONF_DEVICE_IDENTIFIER, DEFAULT_DEVICE_IDENTIFIER_EXISTING
        )
        preferred_oven_mode = self.config_entry.options.get(
            CONF_PREFERRED_OVEN_MODE, ""
        )
        use_legacy_naming = self.config_entry.options.get(
            CONF_USE_LEGACY_NAMING, DEFAULT_USE_LEGACY_NAMING_NEW
        )
        from .entities.oven.const import COOK_MODE_OP_MAP, OP_MODE_OFF

        preferred_mode_options = [
            "",
            *(
                mode
                for mode in COOK_MODE_OP_MAP.values()
                if mode != OP_MODE_OFF
            ),
        ]

        options_schema = vol.Schema(
            {
                vol.Required(
                    CONF_DEVICE_IDENTIFIER, default=current
                ): vol.In(
                    [
                        DEVICE_IDENTIFIER_SERIAL_OR_MAC,
                        DEVICE_IDENTIFIER_MAC_OR_SERIAL,
                    ]
                ),
                vol.Optional(
                    CONF_PREFERRED_OVEN_MODE,
                    description={"suggested_value": preferred_oven_mode},
                ): vol.In(preferred_mode_options),
                vol.Required(
                    CONF_USE_LEGACY_NAMING, default=use_legacy_naming
                ): bool,
            }
        )

        return self.async_show_form(step_id="init", data_schema=options_schema)
