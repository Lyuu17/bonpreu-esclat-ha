"""The sign-in screens."""
from __future__ import annotations

import logging

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_RECONFIGURE, ConfigFlow
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .client import Client
from .const import DOMAIN
from .errors import ApiError, AuthError, CaptchaError
from .household import get_household
from .sign_in import SignIn

_LOGGER = logging.getLogger(__name__)

SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
EMAIL = TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL))
MENU = ["login", "token"]
# Bonpreu's own page asks for a captcha after a few wrong passwords: stop before that
MAX_WRONG = 2
MAX_WRONG_PIN = 3


class Flow(ConfigFlow, domain=DOMAIN):
    _wrong = 0
    _wrong_pin = 0
    _signin = None
    _online = None  # set once we are signing in to the shop

    async def async_step_user(self, user_input=None):
        return self.async_show_menu(step_id="user", menu_options=MENU)

    async def async_step_reconfigure(self, user_input=None):
        return await self.async_step_login(user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return self.async_show_menu(step_id="reauth_confirm", menu_options=MENU)

    async def async_step_login(self, user_input=None):
        errors = {}
        if user_input:
            # own cookie jar, dropped afterwards; the password is used once and never saved
            session = async_create_clientsession(self.hass, cookie_jar=aiohttp.CookieJar(quote_cookie=False))
            self._signin = SignIn(session)
            try:
                token = await self._signin.start(user_input["email"].strip(), user_input["password"])
                return await (self._finish(token) if token else self.async_step_pin())
            except AuthError:
                self._wrong += 1
                if self._wrong >= MAX_WRONG:
                    return self.async_abort(reason="use_browser")
                errors["base"] = "invalid_login"
            except CaptchaError:
                return self.async_abort(reason="use_browser")
            except ApiError:
                errors["base"] = "cannot_connect"
        return self.async_show_form(step_id="login", errors=errors, data_schema=vol.Schema(
            {vol.Required("email"): EMAIL, vol.Required("password"): SECRET}))

    async def async_step_pin(self, user_input=None):
        errors = {}
        if user_input:
            try:
                if got := await self._signin.pin("".join(filter(str.isdigit, user_input["pin"]))):
                    return await (self._shop_code(got) if self._online else self._finish(got))
            except AuthError:
                self._wrong_pin += 1
                if self._wrong_pin >= MAX_WRONG_PIN:
                    if self._online:
                        return self._done()
                    return self.async_abort(reason="use_browser")
                errors["base"] = "invalid_pin"
            except ApiError as e:
                if self._online:
                    _LOGGER.warning("Bonpreu shop sign-in failed: %s", e)
                    return self._done()
                return self.async_abort(reason="pin_failed")
        return self.async_show_form(step_id="pin", errors=errors, data_schema=vol.Schema({vol.Required("pin"): str}))

    async def async_step_token(self, user_input=None):
        errors = {}
        if user_input:
            try:
                return await self._finish(user_input["refresh_token"].strip())
            except AuthError:
                errors["base"] = "invalid_auth"
            except ApiError:
                errors["base"] = "cannot_connect"
        return self.async_show_form(step_id="token", errors=errors,
                                    data_schema=vol.Schema({vol.Required("refresh_token"): SECRET}))

    async def _finish(self, token):
        self._data = data = {"refresh_token": token}
        client = Client(async_create_clientsession(self.hass, cookie_jar=aiohttp.DummyCookieJar()), token,
                        lambda t: data.update(refresh_token=t))
        await client.login()
        account, self._name = client.account()
        await self.async_set_unique_id(account)
        if self.source in (SOURCE_REAUTH, SOURCE_RECONFIGURE):
            self._abort_if_unique_id_mismatch(reason="wrong_account")
        else:
            self._abort_if_unique_id_configured()
        return await self._shop() if self._signin else self._done()

    async def _shop(self):
        """Carry on into the online shop, for the cart. Receipts work without it."""
        try:
            self._online = await get_household(self.hass).async_online()
            code = await self._signin.shop(*await self._online.sign_in_url())
        except (ApiError, AuthError, CaptchaError) as e:
            _LOGGER.warning("Bonpreu shop sign-in failed: %s", e)
            return self._done()
        return await (self._shop_code(code) if code else self.async_step_pin())

    async def _shop_code(self, code):
        try:
            self._data["shop_token"] = await self._online.exchange(code)
        except (ApiError, AuthError) as e:
            _LOGGER.warning("Bonpreu shop sign-in failed: %s", e)
        return self._done()

    def _done(self):
        if self.source == SOURCE_REAUTH:
            return self.async_update_reload_and_abort(self._get_reauth_entry(), data_updates=self._data)
        if self.source == SOURCE_RECONFIGURE:
            return self.async_update_reload_and_abort(
                self._get_reconfigure_entry(), data_updates=self._data,
                reason="reconfigure_successful" if "shop_token" in self._data else "shop_failed")
        return self.async_create_entry(title=self._name, data=self._data)
