"""What the dashboard card asks for."""
import re

import aiohttp

from custom_components.bonpreu_esclat.const import VERSION

from . import cart
from .helpers import DOMAIN, eq


async def run(hass, shop, entry):
    state = lambda e: hass.states.get(e).state  # noqa: E731
    # the commands the card uses
    user = await hass.auth.async_create_user("t", group_ids=["system-admin"])
    key = hass.auth.async_create_access_token(await hass.auth.async_create_refresh_token(user, "http://localhost/"))
    async with aiohttp.ClientSession() as s:
        async with s.get(f"http://localhost:8129/{DOMAIN}/{VERSION}/bonpreu-esclat-card.js") as r:
            eq(r.status, 200, "card file")
            for part in re.findall(r'(?:from|import) "\./([\w.-]+)"', await r.text()):
                async with s.get(f"http://localhost:8129/{DOMAIN}/{VERSION}/{part}") as piece:
                    eq(piece.status, 200, part)
        async with s.ws_connect("http://localhost:8129/api/websocket") as ws:
            await ws.receive_json()
            await ws.send_json({"type": "auth", "access_token": key})
            eq((await ws.receive_json())["type"], "auth_ok", "websocket")
            n = 0

            async def call(fails=False, **msg):
                nonlocal n
                n += 1
                await ws.send_json({"id": n, **msg, "type": f"{DOMAIN}/{msg['type']}"})
                r = await ws.receive_json()
                assert r["success"] != fails, r
                return r["error"] if fails else r["result"]

            eq(len(await call(type="products")), 3, "products command")
            got = [(r["who"], r["total"], len(r["items"])) for r in await call(type="receipts")]
            eq(got, [("Anna", 8.0, 1), ("Anna", 4.2, 2), ("Anna", 5.25, 2)], "receipts command")
            eq([(p["id"], p["name"], p["price"]) for p in (await call(type="catalog", query="leche"))["items"]], [("2", "ALTRA Llet sencera 1L", 1.1)], "catalog command")
            await call(type="pick", name="ALTRA Llet sencera 1L", product="2")
            eq((await call(type="list", items={"u": "altra llet sencera 1l"}))["items"]["u"]["id"], "2", "remembers the picked product")
            # an item keeps its product, whatever else has the same name
            todo = "todo.shopping_list"
            await hass.config_entries.flow.async_init("shopping_list", context={"source": "user"}, data={})
            await hass.async_block_till_done()
            for product in ("1", "2"):
                await call(type="add", entity=todo, text="Same name (1.00 €)", name="Same name", product=product)
            got = await hass.services.async_call("todo", "get_items", {"entity_id": todo}, blocking=True, return_response=True)
            uids = [i["uid"] for i in got[todo]["items"]]
            found = (await call(type="list", items={u: "Same name" for u in uids}))["items"]
            eq([(found[u]["id"], found[u]["sure"]) for u in uids], [("1", True), ("2", True)], "same name, own product")
            found = (await call(type="list", items={uids[0]: "Changed"}))["items"]
            eq((found[uids[0]]["id"], found[uids[0]]["sure"]), ("1", False), "renamed: a guess")
            await hass.services.async_call("todo", "remove_item", {"entity_id": todo, "item": uids}, blocking=True)
            await call(type="add", entity=todo, text="New", name="New", product="1")
            eq(len(entry.runtime_data.household.saved["items"][todo]), 1, "forgets removed items")
            await call(type="add", entity=todo, text="x", name="x", product="999", fails=True)
            await call(type="add", entity="light.x", text="x", name="x", product="1", fails=True)
            await call(type="add", entity="todo.nothing", text="x", name="x", product="1", fails=True)
            await call(type="pick", name="x", product="999", fails=True)
            await cart.run(hass, shop, entry, call)
            await call(type="variable", name="MARCA Arros rodo 1kg", on=True)
            eq(state("sensor.bonpreu_esclat_price_changes"), "0", "sold by weight")
            await call(type="merge", name="MARCA Llet sencera", into="MARCA Arros rodo 1kg")
            eq(len(await call(type="products")), 2, "merge command")
