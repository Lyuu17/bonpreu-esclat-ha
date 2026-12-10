"""Runs the integration inside a real Home Assistant against a fake Bonpreu. Needs Home Assistant installed:

podman run --rm -v .:/repo --entrypoint python3 ghcr.io/home-assistant/home-assistant:stable /repo/tests/test_home_assistant.py
"""
import asyncio
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
CONFIG = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(HERE.parent / "custom_components", CONFIG / "custom_components")
(CONFIG / "configuration.yaml").write_text("frontend:\nhttp:\n  server_port: 8129\n")
sys.path[:0] = [str(HERE), str(CONFIG)]

from homeassistant import bootstrap  # noqa: E402
from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.runner import RuntimeConfig  # noqa: E402

from fake_bonpreu import FakeBonpreu  # noqa: E402

DOMAIN = "bonpreu_esclat"


def eq(got, want, what):
    assert got == want, f"{what}: got {got!r}, want {want!r}"


async def menu(hass, choice, entry=None):
    flows = hass.config_entries.flow
    if entry:
        flow_id = next(f["flow_id"] for f in flows.async_progress() if f["context"]["source"] == "reauth")
    else:
        flow_id = (await flows.async_init(DOMAIN, context={"source": "user"}))["flow_id"]
    r = await flows.async_configure(flow_id, {"next_step_id": choice})
    return lambda data: flows.async_configure(r["flow_id"], data)


async def sign_in_tests(hass, shop):
    login = {"email": "a@example.invalid", "password": "good"}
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

    step = await menu(hass, "token")
    eq((await step({"refresh_token": "nope"}))["errors"], {"base": "invalid_auth"}, "wrong token")

    step = await menu(hass, "login")
    await step(login)
    r = await step({"pin": " 123 456 "})
    eq(r["type"].value, "create_entry", "signed in with PIN")
    eq(list(r["data"]), ["refresh_token"], "only the token is saved")
    await hass.async_block_till_done()
    return r["result"]


async def main():
    shop = FakeBonpreu()
    await shop.start()
    hass = await bootstrap.async_setup_hass(RuntimeConfig(config_dir=str(CONFIG), skip_pip=True))
    import custom_components.bonpreu_esclat.client as client
    from custom_components.bonpreu_esclat import coordinator as coordinator_module
    shop.point(client)
    await hass.async_start()
    try:
        entry = await sign_in_tests(hass, shop)
        eq(entry.state, ConfigEntryState.LOADED, "loaded")
        c = entry.runtime_data
        state = lambda e: hass.states.get(e).state  # noqa: E731
        for _ in range(50):  # the catalog loads in the background
            if c.catalog.search("arros"):
                break
            await asyncio.sleep(0.1)

        spent = hass.states.get("sensor.bonpreu_esclat_spent_this_month").attributes
        eq((spent["months"], spent["receipts"], spent["unreadable_receipts"]), ({"2026-01": 17.45}, 3, 1), "receipts")
        eq(state("sensor.bonpreu_esclat_last_receipt"), "8.0", "last receipt")
        eq(state("sensor.bonpreu_esclat_price_changes"), "1", "price changes")
        rice = next(p for p in c.data if p["name"].startswith("MARCA Arros"))
        eq([h["price"] for h in rice["history"]], [2.0, 1.5], "price history skips the receipt that does not add up")
        eq(rice["image"], "https://shop/1.jpg", "catalog photo")
        eq({p["name"] for p in c.data}, {"MARCA Arros rodo 1kg", "MARCA Llet sencera", "POMES (kg)"}, "products")

        # refresh: nothing twice, and the rotated token is saved
        before = len(shop.downloads)
        await hass.services.async_call("button", "press", {"entity_id": "button.bonpreu_esclat_refresh"}, blocking=True)
        await asyncio.sleep(1)
        await hass.async_block_till_done()
        eq(len(shop.downloads), before, "receipts are downloaded once")
        c.client._access = None
        await c.async_refresh()
        eq(entry.data["refresh_token"], shop.refresh, "new token saved")
        shop.access = "expired early"
        await c.async_refresh()
        eq((c.last_update_success, entry.data["refresh_token"]), (True, shop.refresh), "renews an expired access token")

        # the commands the card uses
        user = await hass.auth.async_create_user("t", group_ids=["system-admin"])
        key = hass.auth.async_create_access_token(await hass.auth.async_create_refresh_token(user, "http://localhost/"))
        import aiohttp
        async with aiohttp.ClientSession() as s:
            async with s.get(f"http://localhost:8129/{DOMAIN}/bonpreu-esclat-card.js") as r:
                eq(r.status, 200, "card file")
            async with s.ws_connect("http://localhost:8129/api/websocket") as ws:
                await ws.receive_json()
                await ws.send_json({"type": "auth", "access_token": key})
                eq((await ws.receive_json())["type"], "auth_ok", "websocket")
                n = 0

                async def call(**msg):
                    nonlocal n
                    n += 1
                    await ws.send_json({"id": n, **msg, "type": f"{DOMAIN}/{msg['type']}"})
                    r = await ws.receive_json()
                    assert r["success"], r
                    return r["result"]

                eq(len(await call(type="products")), 3, "products command")
                eq([p["id"] for p in await call(type="catalog", query="arros rodo")], ["1"], "catalog command")
                await call(type="variable", name="MARCA Arros rodo 1kg", on=True)
                eq(state("sensor.bonpreu_esclat_price_changes"), "0", "sold by weight")
                await call(type="merge", name="MARCA Llet sencera", into="MARCA Arros rodo 1kg")
                eq(len(await call(type="products")), 2, "merge command")

        # survives a reload, and nothing private is on disk
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        eq((len(entry.runtime_data.data), len(shop.downloads)), (2, before), "reload keeps merges and receipts")
        from homeassistant.helpers.storage import Store
        saved = str(await Store(hass, 1, DOMAIN).async_load())
        assert "/9j/" not in saved and "good" not in saved and len(saved) < 5000, "only parsed receipts are saved"

        # shop down: receipts still work
        shop.catalog_down = True
        real, coordinator_module.CATALOG_AGE = coordinator_module.CATALOG_AGE, -1
        c = entry.runtime_data
        await c.async_catalog()
        eq(len(c.catalog.search("arros rodo")), 1, "old catalog kept when the shop refuses")
        coordinator_module.CATALOG_AGE = real

        # Bonpreu cancels the token: HA asks to sign in again, and that works
        c.client._access, shop.refresh = None, "revoked"
        await c.async_refresh()
        await hass.async_block_till_done()
        shop.ask_pin = False
        step = await menu(hass, "login", entry)
        eq((await step({"email": "a@example.invalid", "password": "good"}))["reason"], "reauth_successful", "sign in again")
        await hass.async_block_till_done()
        eq((entry.state, entry.data["refresh_token"]), (ConfigEntryState.LOADED, shop.refresh), "works again")
        print("home assistant ok")
    finally:
        await hass.async_stop(force=True)
        await shop.stop()


asyncio.run(main())
