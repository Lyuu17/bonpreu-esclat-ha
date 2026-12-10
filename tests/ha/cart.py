"""The online shop: prices, offers, signing in and filling the cart."""
from homeassistant.util import dt as dt_util

from .helpers import LOADED, eq, person


async def reconfigure(hass, entry, who="anna"):
    flows = hass.config_entries.flow
    r = await flows.async_init(entry.domain, context={"source": "reconfigure", "entry_id": entry.entry_id})
    return r["flow_id"], await flows.async_configure(r["flow_id"], person(who))


async def run(hass, bonpreu, entry, call):
    shop, home = bonpreu.shop, entry.runtime_data.household
    rice = "marca arròs rodó 1kg paquet"

    # signed in when the account was added, right after the receipts
    got = await call(type="list", items={n: n for n in (rice, "altra llet sencera", "MARCA Arros rodo 1kg", "no such thing")})
    eq({n: (i["id"], i["price"], i["sure"]) for n, i in got["items"].items()},
       {rice: ("1", 1.5, True), "altra llet sencera": ("2", 1.1, True), "MARCA Arros rodo 1kg": ("1", 1.5, True)}, "shop prices")
    eq(got["items"][rice]["offers"], [{"id": "x", "text": "2a unitat 50% de descompte"}], "offers")
    eq(got["carts"], [{"id": entry.entry_id, "name": "Anna"}], "whose cart")

    eq(home.saved["matches"]["MARCA Arros rodo 1kg"], {"id": "1", "name": "MARCA Arròs rodó 1kg paquet", "sure": True}, "matched by price")

    # the shipped list settles guesses, never what this home is sure of
    home.known = {"MARCA Arros rodo 1kg": {"id": "2", "name": "wrong", "sure": True}, "POMES (kg)": {"id": "2", "name": "Pomes", "sure": True}}
    eq((home.matches["MARCA Arros rodo 1kg"]["id"], home.matches["POMES (kg)"]["id"]), ("1", "2"), "shipped list")
    home.known = {}

    # filling the cart tops it up and never takes anything out
    cart = {"type": "fill_cart", "cart": entry.entry_id}
    shop.carts["anna"] = {"1": 1, "77": 4}
    eq(await call(**cart, items={"1": 3, "2": 1}), {"added": 3, "missing": [], "total": 4.5}, "fill cart")
    eq(shop.carts["anna"], {"1": 3, "77": 4, "2": 1}, "cart")
    eq((await call(**cart, items={"1": 3, "2": 1}))["added"], 0, "pressing twice adds nothing")
    eq(await call(**cart, items={"1": 2}), {"added": 0, "missing": [], "total": 4.5}, "never takes out")
    shop.sold_out = True
    eq((await call(**cart, items={"2": 5}))["missing"], ["2"], "says what did not get in")
    shop.sold_out = False
    for bad in ({"999": 1}, {"1": 1, "999": 1}, {"1": 0}, {"1": 100}, {"../x": 1}, {}):
        await call(**cart, items=bad, fails=True)
    await call(type="fill_cart", cart="someone else", items={"1": 1}, fails=True)

    # an online order tells exactly what was bought
    receipt = next(r for r in home.saved["receipts"].values() if any(i["name"] == "MARCA Arros rodo 1kg" for i in r["items"]))
    shop.orders = [{"id": "o-1", "finalPrice": {"amount": str(receipt["total"])}, "delivery": {"slot": {"startDate": receipt["when"][:10] + "T11:00"}}},
                   {"id": "o-2", "finalPrice": {"amount": "9999"}, "delivery": {"slot": {"startDate": "2026-01-01T11:00"}}}]
    await home.async_orders(entry.runtime_data)
    eq((list(home.saved["orders"]), home.matches["MARCA Arros rodo 1kg"]), (["o-1"], {"id": "2", "name": "MARCA Arros rodo 1kg", "sure": True}), "order")
    got = next(r for r in await call(type="receipts") if r["changes"])
    eq((got["when"], [(c["what"], c["ordered"]["name"], c["ordered"]["qty"], c["ordered"]["price"], [p["name"] for p in c["came"]]) for c in got["changes"]]),
       (receipt["when"], [("replaced", "Cols", 2, 1.25, ["Naps"]), ("missing", "Pa", 1, 1.25, []), ("missing", "Sal", 1, 1.25, [])]), "changes to the order")
    # also right at the start, while the account is still loading
    home.saved["orders"].clear()
    accounts, type(home).accounts = type(home).accounts, property(lambda self: [])
    await home.async_catalog(entry.runtime_data)
    type(home).accounts = accounts
    eq(list(home.saved["orders"]), ["o-1"], "orders at the start")

    # what comes back later, and a bad order in between
    today = str(dt_util.now().date())
    shop.orders = [{**shop.orders[0], "id": "bad", "delivery": {"slot": {"startDate": today}}}, {**shop.orders[0], "delivery": {"slot": {"startDate": today}}}]
    home.saved["orders"]["bad"] = {"account": "x", "day": today, "receipt": home.saved["orders"]["o-1"]["receipt"], "products": {}}
    home.saved["orders"]["o-1"]["day"], shop.returned = today, True
    before = home.updated
    await home.async_orders(entry.runtime_data)
    eq([c["what"] for c in home.saved["orders"]["o-1"]["changes"]], ["replaced", "missing", "missing", "returned"], "returned later")
    assert home.updated > before and hass.states.get("sensor.bonpreu_esclat_price_changes").attributes["updated"] == home.updated
    shop.returned = False
    shop.orders = [{"id": "o-3"}]
    await home.async_orders(entry.runtime_data)  # unreadable answers only log
    home.saved["orders"].clear()
    await home.async_rebuild()

    # an unreadable cart is not an empty cart
    posts, shop.no_cart = shop.posts, True
    await call(**cart, items={"1": 9}, fails=True)
    eq(shop.posts, posts, "nothing added blindly")
    shop.no_cart = False

    # an expired device token is not a lost sign-in
    home.saved["device"]["token"], shop.access["anna"] = "expired", "expired"
    await call(**cart, items={"1": 1})

    # access tokens expire, and the new sign-in token is saved
    shop.access["anna"] = "expired"
    await call(**cart, items={"1": 1})
    eq(entry.data["shop_token"], shop.refresh["anna"], "rotated shop token saved")
    shop.access["anna"], shop.refresh["anna"] = "expired", "revoked"
    eq((await call(**cart, items={"1": 1}, fails=True))["code"], "signed_out", "shop sign-in expired")

    # shop down: the list still works
    entry.runtime_data.household._online._prices.clear()
    shop.broken = True
    eq((await call(type="list", items={"u": rice}))["items"], {}, "no prices while the shop is down")
    got = await call(type="catalog", query="arros rodo")
    eq((got["live"], [p["id"] for p in got["items"]]), (False, ["1"]), "own search while the shop is down")

    # signing in again: shop down, forged answer, wrong person, then with a second PIN
    bonpreu.ask_pin = False
    old = entry.data["shop_token"]
    eq((await reconfigure(hass, entry))[1]["reason"], "shop_failed", "shop down")
    await hass.async_block_till_done()
    shop.broken, shop.forged = False, True
    eq((await reconfigure(hass, entry))[1]["reason"], "shop_failed", "forged shop answer refused")
    await hass.async_block_till_done()
    shop.forged = False
    eq((entry.state, entry.data["shop_token"]), (LOADED, old), "receipts go on")
    eq((await reconfigure(hass, entry, "biel"))[1]["reason"], "wrong_account", "someone else's login")
    shop.ask_pin = True
    flow, step = await reconfigure(hass, entry)
    eq(step["step_id"], "pin", "PIN for the shop")
    r = await hass.config_entries.flow.async_configure(flow, {"pin": "123456"})
    eq(r["reason"], "reconfigure_successful", "signed in to the shop")
    shop.ask_pin, bonpreu.ask_pin = False, True
    await hass.async_block_till_done()
    eq(entry.data["shop_token"], shop.refresh["anna"], "shop token saved")
    shop.carts["anna"] = {}
    eq((await call(**cart, items={"1": 2}))["added"], 2, "cart works again")
    eq(set(entry.data), {"refresh_token", "shop_token"}, "only tokens are saved")
