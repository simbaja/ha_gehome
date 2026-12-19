"""Offline unit tests for GE Home config, reauth, MFA, and options flows."""

from collections.abc import Coroutine
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from gehomesdk import (
    GeAuthFailedError,
    GeAuthTermsRequiredError,
    GeGeneralServerError,
    GeLoginResult,
    GeNotAuthenticatedError,
)
from homeassistant.const import CONF_PASSWORD, CONF_REGION, CONF_USERNAME
from homeassistant.data_entry_flow import AbortFlow, FlowResultType

from custom_components.ge_home.config_flow import (
    CONF_MFA_CODE,
    CONF_MFA_RESEND,
    GeHomeConfigFlow,
    GeHomeOptionsFlow,
)
from custom_components.ge_home.const import (
    CONF_DEVICE_IDENTIFIER,
    CONF_ENTITY_IDENTIFIERS,
    CONF_PREFERRED_OVEN_MODE,
    CONF_REFRESH_TOKEN,
    CONF_USE_LEGACY_NAMING,
    DEVICE_IDENTIFIER_MAC_OR_SERIAL,
    DEVICE_IDENTIFIER_SERIAL_OR_MAC,
)


def _close_coro(coro: Coroutine[object, object, object]) -> None:
    """Close unawaited coroutines passed to mocked async_create_task."""
    coro.close()


def _make_mock_hass(existing_entry: object | None = None) -> MagicMock:
    """Create a minimal mocked HomeAssistant instance for flow tests."""
    hass = MagicMock()
    hass.config_entries = MagicMock()
    hass.config_entries.async_get_entry = MagicMock(return_value=existing_entry)
    hass.config_entries.async_update_entry = MagicMock()
    hass.config_entries.async_schedule_reload = MagicMock()
    hass.config_entries.async_reload = AsyncMock(return_value=True)
    hass.async_create_task = MagicMock(side_effect=_close_coro)
    return hass


def _make_mock_session() -> MagicMock:
    """Create a minimal mocked aiohttp.ClientSession."""
    session = MagicMock()
    session.cookie_jar = MagicMock()
    session.cookie_jar.clear = MagicMock()
    return session


def _new_flow(
    hass: MagicMock | None = None,
    *,
    entry_id: str | None = None,
) -> GeHomeConfigFlow:
    """Instantiate a GeHomeConfigFlow with mocked hass and flow helpers."""
    flow = GeHomeConfigFlow()
    flow.hass = hass or _make_mock_hass()
    flow.context = {"entry_id": entry_id} if entry_id else {}
    flow.async_set_unique_id = AsyncMock()
    setattr(flow, "_abort_if_unique_id_configured", MagicMock())
    return flow


class TestGeHomeConfigFlow(unittest.IsolatedAsyncioTestCase):
    """Tests for GeHomeConfigFlow user, MFA, and reauth steps."""

    async def test_user_step_shows_form_initially(self) -> None:
        flow = _new_flow()
        result = await flow.async_step_user(None)
        self.assertEqual(FlowResultType.FORM, result.get("type"))
        self.assertEqual("user", result.get("step_id"))

    async def test_user_step_rejects_blank_username(self) -> None:
        flow = _new_flow()
        result = await flow.async_step_user(
            {CONF_USERNAME: "   ", CONF_PASSWORD: "secret", CONF_REGION: "US"}
        )
        self.assertEqual(FlowResultType.FORM, result.get("type"))
        self.assertEqual({"base": "invalid_auth"}, result.get("errors"))

    async def test_user_step_aborts_if_already_configured(self) -> None:
        flow = _new_flow()
        setattr(
            flow,
            "_abort_if_unique_id_configured",
            MagicMock(side_effect=AbortFlow("already_configured")),
        )
        with self.assertRaises(AbortFlow) as ctx:
            await flow.async_step_user(
                {CONF_USERNAME: "User@Example.com", CONF_PASSWORD: "pw", CONF_REGION: "US"}
            )
        self.assertEqual("already_configured", ctx.exception.reason)
        flow.async_set_unique_id.assert_awaited_once_with("user@example.com")  # type: ignore[attr-defined]

    async def test_user_step_rejects_blank_password_or_invalid_region(self) -> None:
        flow = _new_flow()
        bad_pw = await flow.async_step_user(
            {CONF_USERNAME: "user@example.com", CONF_PASSWORD: "  ", CONF_REGION: "US"}
        )
        self.assertEqual({"base": "invalid_auth"}, bad_pw.get("errors"))

        bad_region = await flow.async_step_user(
            {CONF_USERNAME: "user@example.com", CONF_PASSWORD: "pw", CONF_REGION: "JP"}
        )
        self.assertEqual({"base": "invalid_auth"}, bad_region.get("errors"))

    async def test_user_step_success_without_mfa(self) -> None:
        flow = _new_flow()
        mock_login = MagicMock()
        mock_login.async_login = AsyncMock(
            return_value=GeLoginResult(
                mfa_required=False,
                token={"refresh_token": "tok_123"},
            )
        )

        with (
            patch(
                "custom_components.ge_home.config_flow.async_create_clientsession",
                return_value=_make_mock_session(),
            ),
            patch(
                "custom_components.ge_home.config_flow.GeSmartHqLogin",
                return_value=mock_login,
            ),
        ):
            result = await flow.async_step_user(
                {CONF_USERNAME: " User@Example.com ", CONF_PASSWORD: " pw ", CONF_REGION: "us"}
            )

        self.assertEqual(FlowResultType.CREATE_ENTRY, result.get("type"))
        self.assertEqual("user@example.com", result.get("title"))
        self.assertEqual(
            {
                CONF_USERNAME: "user@example.com",
                CONF_PASSWORD: "pw",
                CONF_REGION: "US",
                CONF_REFRESH_TOKEN: "tok_123",
            },
            result.get("data"),
        )
        self.assertEqual({CONF_USE_LEGACY_NAMING: False}, result.get("options"))

    async def test_user_step_success_without_refresh_token(self) -> None:
        flow = _new_flow()
        mock_login = MagicMock()
        mock_login.async_login = AsyncMock(
            return_value=GeLoginResult(mfa_required=False, token={})
        )

        with (
            patch(
                "custom_components.ge_home.config_flow.async_create_clientsession",
                return_value=_make_mock_session(),
            ),
            patch(
                "custom_components.ge_home.config_flow.GeSmartHqLogin",
                return_value=mock_login,
            ),
        ):
            result = await flow.async_step_user(
                {CONF_USERNAME: "user@example.com", CONF_PASSWORD: "pw", CONF_REGION: "US"}
            )

        self.assertEqual(FlowResultType.CREATE_ENTRY, result.get("type"))
        data = result.get("data") or {}
        self.assertNotIn(CONF_REFRESH_TOKEN, data)

    async def test_user_step_login_error_mappings(self) -> None:
        cases: list[tuple[Exception, str]] = [
            (TimeoutError(), "cannot_connect"),
            (GeGeneralServerError(500, "srv"), "cannot_connect"),
            (GeAuthTermsRequiredError("terms"), "terms_required"),
            (GeAuthFailedError("bad"), "invalid_auth"),
            (GeNotAuthenticatedError("unauth"), "invalid_auth"),
            (RuntimeError("boom"), "unknown"),
        ]
        for exc, expected_err in cases:
            with self.subTest(exc=type(exc).__name__):
                flow = _new_flow()
                mock_login = MagicMock()
                mock_login.async_login = AsyncMock(side_effect=exc)
                with (
                    patch(
                        "custom_components.ge_home.config_flow.async_create_clientsession",
                        return_value=_make_mock_session(),
                    ),
                    patch(
                        "custom_components.ge_home.config_flow.GeSmartHqLogin",
                        return_value=mock_login,
                    ),
                ):
                    result = await flow.async_step_user(
                        {
                            CONF_USERNAME: "user@example.com",
                            CONF_PASSWORD: "pw",
                            CONF_REGION: "US",
                        }
                    )
                self.assertEqual(FlowResultType.FORM, result.get("type"))
                self.assertEqual({"base": expected_err}, result.get("errors"))

    async def test_mfa_flow_full_lifecycle(self) -> None:
        flow = _new_flow()
        mock_login = MagicMock()
        mock_login.async_login = AsyncMock(
            return_value=GeLoginResult(mfa_required=True, mfa_methods=["sms", "email"])
        )
        mock_login.async_send_code = AsyncMock()
        mock_login.async_submit_code = AsyncMock(return_value={"refresh_token": "mfa_tok"})

        with (
            patch(
                "custom_components.ge_home.config_flow.async_create_clientsession",
                return_value=_make_mock_session(),
            ),
            patch(
                "custom_components.ge_home.config_flow.GeSmartHqLogin",
                return_value=mock_login,
            ),
        ):
            step1 = await flow.async_step_user(
                {CONF_USERNAME: "user@example.com", CONF_PASSWORD: "pw", CONF_REGION: "US"}
            )
            self.assertEqual(FlowResultType.FORM, step1.get("type"))
            self.assertEqual("mfa", step1.get("step_id"))
            mock_login.async_send_code.assert_awaited_once_with("email")

            # Resend code
            resend = await flow.async_step_mfa({CONF_MFA_RESEND: True})
            self.assertEqual(FlowResultType.FORM, resend.get("type"))
            self.assertEqual({}, resend.get("errors"))
            self.assertEqual(2, mock_login.async_send_code.await_count)

            # Empty code fails validation
            blank = await flow.async_step_mfa({CONF_MFA_CODE: "   "})
            self.assertEqual({"base": "invalid_mfa_code"}, blank.get("errors"))

            # Valid code finishes entry creation
            done = await flow.async_step_mfa({CONF_MFA_CODE: "123456"})
            self.assertEqual(FlowResultType.CREATE_ENTRY, done.get("type"))
            data = done.get("data") or {}
            self.assertEqual("mfa_tok", data.get(CONF_REFRESH_TOKEN))

    async def test_mfa_send_and_submit_error_paths(self) -> None:
        flow = _new_flow()
        mock_login = MagicMock()
        mock_login.async_login = AsyncMock(
            return_value=GeLoginResult(mfa_required=True, mfa_methods=["sms"])
        )
        mock_login.async_send_code = AsyncMock(side_effect=TimeoutError())

        with (
            patch(
                "custom_components.ge_home.config_flow.async_create_clientsession",
                return_value=_make_mock_session(),
            ),
            patch(
                "custom_components.ge_home.config_flow.GeSmartHqLogin",
                return_value=mock_login,
            ),
        ):
            send_err = await flow.async_step_user(
                {CONF_USERNAME: "user@example.com", CONF_PASSWORD: "pw", CONF_REGION: "US"}
            )
        self.assertEqual("user", send_err.get("step_id"))
        self.assertEqual({"base": "cannot_connect"}, send_err.get("errors"))

        # Direct MFA submit errors
        for exc, expected_err in [
            (TimeoutError(), "cannot_connect"),
            (GeGeneralServerError(502, "bad"), "cannot_connect"),
            (GeAuthFailedError("wrong"), "invalid_mfa_code"),
            (RuntimeError("boom"), "unknown"),
        ]:
            with self.subTest(exc=type(exc).__name__):
                mfa_flow = _new_flow()
                sub_login = MagicMock()
                sub_login.async_submit_code = AsyncMock(side_effect=exc)
                setattr(mfa_flow, "_login", sub_login)
                res = await mfa_flow.async_step_mfa({CONF_MFA_CODE: "999999"})
                self.assertEqual("mfa", res.get("step_id"))
                self.assertEqual({"base": expected_err}, res.get("errors"))

        # Missing _login guard
        orphan_flow = _new_flow()
        res_orphan = await orphan_flow.async_step_mfa({CONF_MFA_CODE: "999999"})
        self.assertEqual({"base": "unknown"}, res_orphan.get("errors"))

    async def test_reauth_flow_updates_entry_and_aborts(self) -> None:
        identifiers = {"AABB": {"mode": "serial_or_mac", "identifier": "AB123456"}}
        existing_entry = SimpleNamespace(
            entry_id="entry_1",
            data={
                CONF_USERNAME: "user@example.com",
                CONF_REGION: "US",
                CONF_ENTITY_IDENTIFIERS: identifiers,
            },
            options={},
            update_listeners=[],
        )
        hass = _make_mock_hass(existing_entry=existing_entry)
        flow = _new_flow(hass=hass, entry_id="entry_1")

        # Initial reauth step always shows the form first
        form = await flow.async_step_reauth(
            {CONF_USERNAME: "user@example.com", CONF_REGION: "US"}
        )
        self.assertEqual(FlowResultType.FORM, form.get("type"))
        self.assertEqual("reauth", form.get("step_id"))

        mock_login = MagicMock()
        mock_login.async_login = AsyncMock(
            return_value=GeLoginResult(
                mfa_required=False,
                token={"refresh_token": "new_tok"},
            )
        )
        with (
            patch(
                "custom_components.ge_home.config_flow.async_create_clientsession",
                return_value=_make_mock_session(),
            ),
            patch(
                "custom_components.ge_home.config_flow.GeSmartHqLogin",
                return_value=mock_login,
            ),
        ):
            done = await flow.async_step_reauth(
                {
                    CONF_USERNAME: "user@example.com",
                    CONF_PASSWORD: "new_password",
                    CONF_REGION: "US",
                }
            )

        self.assertEqual(FlowResultType.ABORT, done.get("type"))
        self.assertEqual("reauth_successful", done.get("reason"))
        hass.config_entries.async_update_entry.assert_called_once()
        # Losing these would let entity unique_ids change after a re-login.
        data = hass.config_entries.async_update_entry.call_args.kwargs["data"]
        self.assertEqual(identifiers, data[CONF_ENTITY_IDENTIFIERS])
        self.assertEqual("new_tok", data["refresh_token"])
        hass.config_entries.async_schedule_reload.assert_called_once_with("entry_1")

    async def test_reconfigure_updates_entry_and_reloads(self) -> None:
        existing = SimpleNamespace(
            entry_id="entry_1",
            data={CONF_USERNAME: "old@example.com", CONF_REGION: "US"},
            update_listeners=[],
        )
        hass = _make_mock_hass(existing)
        flow = _new_flow(hass, entry_id="entry_1")

        form = await flow.async_step_reconfigure(None)
        self.assertEqual(FlowResultType.FORM, form.get("type"))
        self.assertEqual("reconfigure", form.get("step_id"))

        mock_login = MagicMock()
        mock_login.async_login = AsyncMock(
            return_value=GeLoginResult(
                mfa_required=False,
                token={"refresh_token": "reconf_tok"},
            )
        )
        with (
            patch(
                "custom_components.ge_home.config_flow.async_create_clientsession",
                return_value=_make_mock_session(),
            ),
            patch(
                "custom_components.ge_home.config_flow.GeSmartHqLogin",
                return_value=mock_login,
            ),
        ):
            done = await flow.async_step_reconfigure(
                {
                    CONF_USERNAME: "new@example.com",
                    CONF_PASSWORD: "new_password",
                    CONF_REGION: "EU",
                }
            )

        self.assertEqual(FlowResultType.ABORT, done.get("type"))
        self.assertEqual("reconfigure_successful", done.get("reason"))
        hass.config_entries.async_update_entry.assert_called_once()
        hass.config_entries.async_schedule_reload.assert_called_once_with("entry_1")


class TestGeHomeOptionsFlow(unittest.IsolatedAsyncioTestCase):
    """Tests for GeHomeOptionsFlow."""

    async def test_options_flow_form_and_save(self) -> None:
        options_flow = GeHomeOptionsFlow()
        mock_entry = SimpleNamespace(
            options={
                CONF_DEVICE_IDENTIFIER: DEVICE_IDENTIFIER_SERIAL_OR_MAC,
                CONF_PREFERRED_OVEN_MODE: "",
                CONF_USE_LEGACY_NAMING: True,
            }
        )
        with patch.object(
            GeHomeOptionsFlow, "config_entry", new=mock_entry, create=True
        ):
            form = await options_flow.async_step_init(None)
            self.assertEqual(FlowResultType.FORM, form.get("type"))
            self.assertEqual("init", form.get("step_id"))

            submitted = {
                CONF_DEVICE_IDENTIFIER: DEVICE_IDENTIFIER_MAC_OR_SERIAL,
                CONF_PREFERRED_OVEN_MODE: "Bake",
                CONF_USE_LEGACY_NAMING: False,
            }
            done = await options_flow.async_step_init(submitted)
            self.assertEqual(FlowResultType.CREATE_ENTRY, done.get("type"))
            self.assertEqual(submitted, done.get("data"))

    async def test_options_flow_preferred_oven_mode_is_optional(self) -> None:
        options_flow = GeHomeOptionsFlow()
        mock_entry = SimpleNamespace(
            options={
                CONF_DEVICE_IDENTIFIER: DEVICE_IDENTIFIER_SERIAL_OR_MAC,
                CONF_PREFERRED_OVEN_MODE: "Bake",
                CONF_USE_LEGACY_NAMING: True,
            }
        )
        with patch.object(
            GeHomeOptionsFlow, "config_entry", new=mock_entry, create=True
        ):
            form = await options_flow.async_step_init(None)
            schema = form.get("data_schema")
            assert schema is not None

            omitted_input = {
                CONF_DEVICE_IDENTIFIER: DEVICE_IDENTIFIER_SERIAL_OR_MAC,
                CONF_USE_LEGACY_NAMING: True,
            }
            validated = schema(omitted_input)
            self.assertNotIn(CONF_PREFERRED_OVEN_MODE, validated)

            done = await options_flow.async_step_init(validated)
            self.assertEqual(FlowResultType.CREATE_ENTRY, done.get("type"))
            self.assertEqual(
                {
                    CONF_DEVICE_IDENTIFIER: DEVICE_IDENTIFIER_SERIAL_OR_MAC,
                    CONF_PREFERRED_OVEN_MODE: "",
                    CONF_USE_LEGACY_NAMING: True,
                },
                done.get("data"),
            )

            blank_input = {
                CONF_DEVICE_IDENTIFIER: DEVICE_IDENTIFIER_SERIAL_OR_MAC,
                CONF_PREFERRED_OVEN_MODE: "",
                CONF_USE_LEGACY_NAMING: True,
            }
            done_blank = await options_flow.async_step_init(schema(blank_input))
            self.assertEqual(FlowResultType.CREATE_ENTRY, done_blank.get("type"))
            self.assertEqual(blank_input, done_blank.get("data"))


if __name__ == "__main__":
    unittest.main()
