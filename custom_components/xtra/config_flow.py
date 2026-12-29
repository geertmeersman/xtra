"""Config flow for Xtra integration."""

import logging

from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .client import XtraClient
from .const import CONF_B2C_COOKIES, CONF_SESSION, CONF_SESSION_BFF, DOMAIN
from .exceptions import XtraAuthError

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class XtraConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Xtra (MFA)."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._username = None
        self._password = None
        self._login_state = None
        self._client = None

    async def async_step_user(self, user_input=None):
        """Step 1: username + password."""
        errors = {}

        if user_input is not None:
            self._username = user_input[CONF_USERNAME]
            self._password = user_input[CONF_PASSWORD]
            self._client = XtraClient(self.hass, self._username, self._password)

            try:
                self._login_state = await self._client.start_login()
                masked = self._login_state.get("masked_phone", "your phone")
                return await self.async_step_mfa(
                    description_placeholders={"phone": masked}
                )
            except XtraAuthError as err:
                _LOGGER.error("Login failed: %s", err)
                if "sms_rate_limit" in str(err):
                    errors["base"] = "sms_rate_limit"
                else:
                    errors["base"] = "invalid_auth"
                await self._client.close()
            except Exception as err:
                _LOGGER.exception("Unexpected error: %s", err)
                errors["base"] = "cannot_connect"
                await self._client.close()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_USERNAME): str,
                    vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
                }
            ),
            errors=errors,
        )

    async def async_step_mfa(self, user_input=None, description_placeholders=None):
        """Step 2: SMS code."""
        errors = {}

        if user_input is not None:
            sms_code = user_input.get("sms_code", "").strip()
            try:
                await self._client.complete_login(sms_code, self._login_state)
                cookies = self._client.get_session_cookies()
            except XtraAuthError as err:
                _LOGGER.error("MFA failed: %s", err)
                errors["base"] = "invalid_auth"
                await self._client.close()
            except Exception as err:
                _LOGGER.exception("Unexpected MFA error: %s", err)
                errors["base"] = "cannot_connect"
                await self._client.close()
            else:
                try:
                    await self.async_set_unique_id(self._username.lower())
                    self._abort_if_unique_id_configured()

                    return self.async_create_entry(
                        title=f"Xtra ({self._username})",
                        data={
                            CONF_USERNAME: self._username,
                            CONF_PASSWORD: self._password,
                            CONF_SESSION_BFF: cookies["session_bff"],
                            CONF_SESSION: cookies.get("session"),
                            CONF_B2C_COOKIES: cookies.get("b2c_cookies", {}),
                        },
                    )
                finally:
                    await self._client.close()

        return self.async_show_form(
            step_id="mfa",
            data_schema=vol.Schema(
                {
                    vol.Required("sms_code"): str,
                }
            ),
            errors=errors,
            description_placeholders=description_placeholders or {},
        )

    async def async_step_reauth(self, entry_data):
        """Handle re-authentication."""
        self._username = entry_data[CONF_USERNAME]
        self._password = entry_data[CONF_PASSWORD]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        """Step 1 of re-auth: confirm/update password and trigger SMS."""
        errors = {}

        if user_input is not None:
            self._password = user_input[CONF_PASSWORD]
            self._client = XtraClient(self.hass, self._username, self._password)
            try:
                self._login_state = await self._client.start_login()
                masked = self._login_state.get("masked_phone", "your phone")
                return await self.async_step_reauth_mfa(
                    description_placeholders={"phone": masked}
                )
            except XtraAuthError as err:
                _LOGGER.error("Re-auth login failed: %s", err)
                if "sms_rate_limit" in str(err):
                    errors["base"] = "sms_rate_limit"
                else:
                    errors["base"] = "invalid_auth"
                await self._client.close()
            except Exception as err:
                _LOGGER.exception("Re-auth unexpected error: %s", err)
                errors["base"] = "cannot_connect"
                await self._client.close()

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_PASSWORD, default=self._password or ""
                    ): PASSWORD_SELECTOR,
                }
            ),
            description_placeholders={"username": self._username},
            errors=errors,
        )

    async def async_step_reauth_mfa(
        self, user_input=None, description_placeholders=None
    ):
        """Step 2 of re-auth: SMS code."""
        errors = {}

        if user_input is not None:
            sms_code = user_input.get("sms_code", "").strip()
            try:
                await self._client.complete_login(sms_code, self._login_state)
                cookies = self._client.get_session_cookies()

                entry = self._get_reauth_entry()
                self.hass.config_entries.async_update_entry(
                    entry,
                    data={
                        **entry.data,
                        CONF_PASSWORD: self._password,
                        CONF_SESSION_BFF: cookies["session_bff"],
                        CONF_SESSION: cookies.get("session"),
                        CONF_B2C_COOKIES: cookies.get("b2c_cookies", {}),
                    },
                )
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")
            except XtraAuthError as err:
                _LOGGER.error("Re-auth MFA failed: %s", err)
                errors["base"] = "invalid_auth"
            except Exception as err:
                _LOGGER.exception("Re-auth MFA unexpected error: %s", err)
                errors["base"] = "cannot_connect"
            finally:
                await self._client.close()

        return self.async_show_form(
            step_id="reauth_mfa",
            data_schema=vol.Schema(
                {
                    vol.Required("sms_code"): str,
                }
            ),
            errors=errors,
            description_placeholders=description_placeholders or {},
        )
