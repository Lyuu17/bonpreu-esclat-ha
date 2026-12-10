"""Signing in: wrong password, captcha, emailed PIN, token."""
from .helpers import eq, menu, person


async def run(hass, shop):
    login = person("anna")
    step = await menu(hass, "login")
    r = await step({**login, "password": "bad"})
    eq((r["step_id"], r["errors"]), ("login", {"base": "invalid_login"}), "wrong password")
    eq((await step({**login, "password": "bad"}))["reason"], "use_browser", "stops before the captcha")

    shop.captcha = "true"
    eq((await (await menu(hass, "login"))(login))["reason"], "use_browser", "captcha is not dodged")
    shop.captcha = "false"

    step = await menu(hass, "login")
    eq((await step(login))["step_id"], "pin", "asks for the emailed PIN")
    for want in ({"base": "invalid_pin"}, {"base": "invalid_pin"}):
        eq((await step({"pin": "000000"}))["errors"], want, "wrong PIN")
    eq((await step({"pin": "000000"}))["reason"], "use_browser", "stops after three wrong PINs")

    shop.forge, shop.ask_pin = "forged", False
    eq((await (await menu(hass, "login"))(login))["errors"], {"base": "cannot_connect"}, "forged answer refused")
    shop.forge, shop.ask_pin = "", True

    step = await menu(hass, "token")
    eq((await step({"refresh_token": "nope"}))["errors"], {"base": "invalid_auth"}, "wrong token")

    step = await menu(hass, "login")
    await step(login)
    r = await step({"pin": " 123 456 "})
    eq(r["type"].value, "create_entry", "signed in with PIN")
    eq((list(r["data"]), r["title"]), (["refresh_token", "shop_token"], "Anna"), "only the tokens are saved")
    await hass.async_block_till_done()
    return r["result"]
