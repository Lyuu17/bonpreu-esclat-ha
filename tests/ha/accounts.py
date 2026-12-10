"""Two people with their own Bonpreu account."""
import asyncio

from homeassistant.helpers.storage import Store

from .helpers import DOMAIN, LOADED, eq, menu, person


async def run(hass, shop, entry):
    home = entry.runtime_data.household
    # second account: everyone sees everything, a shared receipt counts once
    second = (await (await menu(hass, "login"))(person("biel")))["result"]
    await hass.async_block_till_done()
    eq([(r["who"], r["total"]) for r in home.receipts],
       [("Anna", 5.25), ("Anna", 4.2), ("Anna", 8.0), ("Biel", 1.75)], "two accounts")
    months = lambda e: hass.states.get(e).attributes["months"]["2026-01"]  # noqa: E731
    eq(months("sensor.bonpreu_esclat_spent_this_month"), 19.2, "household total")
    eq(months("sensor.bonpreu_esclat_biel_spent_this_month"), 1.75, "one person's total")
    del (data := dict(second.data))["shop_token"]
    hass.config_entries.async_update_entry(second, data=data)
    eq((await (await menu(hass, "login"))(person("biel")))["reason"], "reconfigure_successful", "adding the same account again")
    await hass.async_block_till_done()
    eq((len(hass.config_entries.async_entries(DOMAIN)), second.data["shop_token"]), (2, shop.shop.refresh["biel"]), "connects its cart")
    await hass.services.async_call("button", "press", {"entity_id": "button.bonpreu_esclat_refresh"}, blocking=True)
    await asyncio.sleep(1)
    await hass.async_block_till_done()
    eq([x.last_update_success for x in home.accounts], [True, True], "both refresh")

    # the first account leaves: the household's sensors move to the other one, with only their receipts
    await hass.config_entries.async_remove(entry.entry_id)
    for _ in range(50):
        await hass.async_block_till_done()
        if home.owner == second.entry_id and second.state is LOADED:
            break
        await asyncio.sleep(0.1)
    eq({r["who"] for r in home.receipts}, {"Biel"}, "their receipts leave too")
    eq((months("sensor.bonpreu_esclat_spent_this_month"), hass.states.get("sensor.bonpreu_esclat_anna_spent_this_month")),
       (5.95, None), "sensors after one leaves")
    await hass.config_entries.async_remove(second.entry_id)
    await hass.async_block_till_done()
    eq(await Store(hass, 1, DOMAIN).async_load(), None, "nothing left behind")
