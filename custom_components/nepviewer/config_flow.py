"""Config flow for the NEPViewer integration."""

from collections.abc import Mapping
import logging
from typing import Any, override

from aionepviewer import NepAuthError, NepConnectionError, NepViewer
import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_EMAIL): str,
        probatio.Required(probatio.Secret(CONF_PASSWORD)): str,
    }
)
STEP_REAUTH_DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(probatio.Secret(CONF_PASSWORD)): str,
    }
)


class NEPViewerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for NEPViewer."""

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None and not (
            errors := await self._async_validate_input(user_input)
        ):
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=user_input[CONF_EMAIL],
                data=user_input,
            )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle a reauthentication flow."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the NEPViewer password again."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None and not (
            errors := await self._async_validate_input(
                {**reauth_entry.data, **user_input}
            )
        ):
            self._abort_if_unique_id_mismatch()
            return self.async_update_reload_and_abort(
                reauth_entry, data_updates=user_input
            )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=STEP_REAUTH_DATA_SCHEMA,
            description_placeholders={"email": reauth_entry.data[CONF_EMAIL]},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of the integration."""
        errors: dict[str, str] = {}
        reconfigure_entry = self._get_reconfigure_entry()

        if user_input is not None and not (
            errors := await self._async_validate_input(user_input)
        ):
            self._abort_if_unique_id_mismatch()
            title = reconfigure_entry.title
            # Keep a title the user set, and follow the email otherwise
            if title == reconfigure_entry.data[CONF_EMAIL]:
                title = user_input[CONF_EMAIL]
            return self.async_update_reload_and_abort(
                reconfigure_entry, title=title, data_updates=user_input
            )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA,
                {CONF_EMAIL: reconfigure_entry.data[CONF_EMAIL]},
            ),
            errors=errors,
        )

    async def _async_validate_input(
        self, user_input: Mapping[str, Any]
    ) -> dict[str, str]:
        """Log in to NEPViewer and set the unique ID of the account."""
        client = NepViewer(
            async_get_clientsession(self.hass),
            user_input[CONF_EMAIL],
            user_input[CONF_PASSWORD],
        )
        try:
            auth = await client.authenticate()
        except NepAuthError:
            return {"base": "invalid_auth"}
        except NepConnectionError:
            return {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected exception while logging in")
            return {"base": "unknown"}
        await self.async_set_unique_id(auth.user_info.uid)
        return {}
