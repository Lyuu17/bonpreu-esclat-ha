from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .client import ApiError, AuthError, Client
from .const import DOMAIN

SCHEMA = vol.Schema({vol.Required("refresh_token"): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))})


class Flow(ConfigFlow, domain=DOMAIN):
    async def _form(self, step, user_input, done):
        errors = {}
        if user_input:
            data = {"refresh_token": user_input["refresh_token"].strip()}
            client = Client(async_get_clientsession(self.hass), data["refresh_token"],
                            lambda t: data.update(refresh_token=t))
            try:
                await client.login()
                return done(data)
            except AuthError:
                errors["base"] = "invalid_auth"
            except ApiError:
                errors["base"] = "cannot_connect"
        return self.async_show_form(step_id=step, data_schema=SCHEMA, errors=errors)

    async def async_step_user(self, user_input=None):
        return await self._form("user", user_input, lambda data: self.async_create_entry(title="Bonpreu Esclat", data=data))

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._form("reauth_confirm", user_input, lambda data: self.async_update_reload_and_abort(
            self._get_reauth_entry(), data=data))
