"""Receipts, prices and tokens of one account."""
import asyncio

from homeassistant.helpers.storage import Store

from .helpers import DOMAIN, LOADED, eq


async def run(hass, shop, entry):
    eq(entry.state, LOADED, "loaded")
    c = entry.runtime_data
    home = c.household
    state = lambda e: hass.states.get(e).state  # noqa: E731
    for _ in range(50):  # the catalog loads in the background
        if any(p["image"] for p in home.products):
            break
        await asyncio.sleep(0.1)

    spent = hass.states.get("sensor.bonpreu_esclat_spent_this_month").attributes
    eq((spent["months"], spent["receipts"], spent["unreadable_receipts"]), ({"2026-01": 17.45}, 3, 1), "receipts")
    eq(state("sensor.bonpreu_esclat_last_receipt"), "8.0", "last receipt")
    eq(state("sensor.bonpreu_esclat_price_changes"), "1", "price changes")
    rice = next(p for p in home.products if p["name"].startswith("MARCA Arros"))
    eq([h["price"] for h in rice["history"]], [2.0, 1.5], "price history skips the receipt that does not add up")
    eq(rice["image"], "https://shop/1.jpg", "catalog photo")
    eq({p["name"] for p in home.products}, {"MARCA Arros rodo 1kg", "MARCA Llet sencera", "POMES (kg)"}, "products")

    # refresh: nothing twice, and the rotated token is saved
    before = len(shop.downloads)
    await hass.services.async_call("button", "press", {"entity_id": "button.bonpreu_esclat_refresh"}, blocking=True)
    await asyncio.sleep(1)
    await hass.async_block_till_done()
    eq(len(shop.downloads), before, "receipts are downloaded once")
    c.client._access = None
    await c.async_refresh()
    eq(entry.data["refresh_token"], shop.refresh["anna"], "new token saved")
    shop.access["anna"] = "expired early"
    await c.async_refresh()
    eq((c.last_update_success, entry.data["refresh_token"]), (True, shop.refresh["anna"]), "renews an expired access token")


    return before


async def run_after_reload(hass, shop, entry, before):
    home = entry.runtime_data.household
    next(iter(home.saved["receipts"].values()))["items"][0]["name"] = "1Q MARCA Arros rodo 1kg"
    home.saved["aliases"]["1Q Poma"], home.saved["variable"] = "Pera", ["1Q Pera"]
    await home.async_save()
    home._loaded = False
    # survives a reload, and nothing private is on disk
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    eq((len(home.products), len(shop.downloads)), (2, before), "reload keeps merges and receipts")
    assert "1Q" not in str(home.saved) and home.saved["aliases"]["Poma"] == "Pera", "old names cleaned"
    saved = str(await Store(hass, 1, DOMAIN).async_load())
    assert "/9j/" not in saved and "good" not in saved and len(saved) < 5000, "only parsed receipts are saved"
