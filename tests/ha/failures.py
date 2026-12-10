"""Shop down, token cancelled, wrong person signing in."""
from custom_components.bonpreu_esclat import household as household_module

from .helpers import LOADED, eq, menu, person


async def run(hass, shop, entry):
    home = entry.runtime_data.household
    # shop down: receipts still work
    shop.catalog_down = True
    real, household_module.CATALOG_AGE = household_module.CATALOG_AGE, -1
    c = entry.runtime_data
    await home.async_catalog(entry.runtime_data)
    eq(len(home.catalog.search("arros rodo")), 1, "old catalog kept when the shop refuses")
    household_module.CATALOG_AGE = real

    # Bonpreu cancels the token: HA asks to sign in again, and that works
    c.client._access, shop.refresh["anna"] = None, "revoked"
    await c.async_refresh()
    await hass.async_block_till_done()
    shop.ask_pin = False
    step = await menu(hass, "login", entry)
    eq((await step(person("anna")))["reason"], "reauth_successful", "sign in again")
    await hass.async_block_till_done()
    eq((entry.state, entry.data["refresh_token"]), (LOADED, shop.refresh["anna"]), "works again")

    # the wrong person cannot take over an expired account
    c = entry.runtime_data
    c.client._access, shop.refresh["anna"] = None, "revoked"
    await c.async_refresh()
    await hass.async_block_till_done()
    eq((await (await menu(hass, "login", entry))(person("biel")))["reason"], "wrong_account", "wrong account")
    entry.async_start_reauth(hass)
    await hass.async_block_till_done()
    await (await menu(hass, "login", entry))(person("anna"))
    await hass.async_block_till_done()
