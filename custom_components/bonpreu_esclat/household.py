"""What all Bonpreu accounts share: receipts, products and the shop catalog."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import json
import logging
from pathlib import Path

import aiohttp

from homeassistant.helpers.aiohttp_client import async_create_clientsession, async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .catalog import Catalog, norm
from .const import DOMAIN
from .errors import ApiError, AuthError
from . import matching
from .online import Online
from .parse import drop_label
from .products import build
from .shop import fetch_catalog

_LOGGER = logging.getLogger(__name__)
KNOWN = Path(__file__).parent / "products.json"  # receipt name: shop product
CATALOG_AGE = 7 * 86400


def get_household(hass) -> Household:
    if DOMAIN not in hass.data:
        hass.data[DOMAIN] = Household(hass)
    return hass.data[DOMAIN]


class Household:
    def __init__(self, hass):
        self.hass = hass
        self.owner = None  # entry id of the account that carries the household's sensors
        self.products = []
        self.updated = ""
        self.catalog = Catalog([])
        self.saved = {"receipts": {}, "aliases": {}, "variable": [], "device": {}, "picked": {}, "matches": {}, "orders": {}, "items": {}}
        self._store = Store(hass, 1, DOMAIN)
        self._catalog_store = Store(hass, 1, f"{DOMAIN}.catalog")
        self._lock = asyncio.Lock()
        self._adding = asyncio.Lock()
        self._loaded = False
        self.known = {}
        self._online = None

    async def async_load(self):
        async with self._lock:
            if not self._loaded:
                self.saved.update(await self._store.async_load() or {})
                # names saved before 0.6.3
                for r in self.saved["receipts"].values():
                    for i in r["items"]:
                        i["name"] = drop_label(i["name"])
                self.saved["aliases"] = {drop_label(k): drop_label(v) for k, v in self.saved["aliases"].items()
                                         if drop_label(k) != drop_label(v)}
                self.saved["variable"] = sorted(set(map(drop_label, self.saved["variable"])))
                self.known = {n: {"id": "", **p, "sure": "id" in p and not p.get("guess")} for n, p in json.loads(
                    await self.hass.async_add_executor_job(KNOWN.read_text, "utf-8")).items()}
                self._loaded = True

    async def async_save(self):
        await self._store.async_save(self.saved)

    async def async_online(self):
        await self.async_load()
        if not self._online:
            session = async_create_clientsession(self.hass, cookie_jar=aiohttp.DummyCookieJar())
            self._online = Online(session, self.saved["device"], self.async_save)
        return self._online

    async def async_prices(self, ids):
        """Today's shop prices and offers. Optional: nothing if the shop does not answer."""
        try:
            return await (await self.async_online()).prices(ids) if ids else {}
        except (ApiError, AuthError) as e:
            _LOGGER.warning("Bonpreu shop prices not available: %s", e)
            return {}

    async def async_search(self, query):
        try:
            hits = [p for p in await (await self.async_online()).search(query) if p["id"] in self.catalog]
        except (ApiError, AuthError) as e:
            _LOGGER.warning("Bonpreu shop search not available: %s", e)
            return {"live": False, "items": await self.hass.async_add_executor_job(self.catalog.search, query)}
        # several sizes can share a name
        return {"live": True, "items": [{**self.catalog.get(p["id"]), "price": p["price"], "offers": p["offers"],
                 "name": p["name"] if norm(p["size"]) in norm(p["name"]) else f"{p['name']} {p['size']}"} for p in hits]}

    async def async_pick(self, name, product_id):
        """Remember exactly which product was added to the list under this name."""
        self.saved["picked"][norm(name)] = product_id
        await self.async_save()
        await self.async_rebuild()

    def _find(self, names):
        """{name on the list: (catalog product id, sure)}"""
        mine = {norm(n.removesuffix(" (kg)")): p for p in self.products if p["shop_id"]
                for n in (p["name"], p["full_name"], p["shop_name"], *p["receipt_names"])}
        out = {}
        for name in names:
            if (picked := self.saved["picked"].get(norm(name))) in self.catalog:
                out[name] = picked, True
            elif p := mine.get(norm(name)):
                out[name] = p["shop_id"], p["sure"]
            elif hit := self.catalog.exact(name):
                out[name] = hit["id"], True
            else:
                hit, sure = self.catalog.match(name)
                if hit:
                    out[name] = hit["id"], sure
        return out

    async def async_add(self, entity, text, name, product_id, context):
        """Put an item on a to-do list, and remember which product it is under the item's own id."""
        async def items():
            got = await self.hass.services.async_call("todo", "get_items", {"entity_id": entity}, blocking=True, return_response=True, context=context)
            return {i["uid"]: i["summary"] for i in got[entity]["items"]}

        async with self._adding:
            before = await items()
            await self.hass.services.async_call("todo", "add_item", {"entity_id": entity, "item": text}, blocking=True, context=context)
            after = await items()
            mine = {uid: p for uid, p in self.saved["items"].get(entity, {}).items() if uid in after}
            new = [uid for uid, summary in after.items() if uid not in before and summary == text]
            if len(new) == 1:
                mine[new[0]] = {"id": product_id, "name": norm(name)}
            self.saved["items"][entity] = mine
            await self.async_save()
        self._tell()

    async def async_list(self, items):
        """{item id: what the shop sells under that item}. `items`: {item id: name}."""
        linked = {uid: p for mine in self.saved["items"].values() for uid, p in mine.items()
                  if uid in items and p["id"] in self.catalog}
        by_name = await self.hass.async_add_executor_job(self._find, {n for uid, n in items.items() if uid not in linked})
        # an item whose text was changed may mean something else now
        found = {uid: (linked[uid]["id"], linked[uid]["name"] == norm(n)) if uid in linked else by_name.get(n)
                 for uid, n in items.items()}
        found = {uid: hit for uid, hit in found.items() if hit}
        prices = await self.async_prices([i for i, _ in found.values()])
        return {n: {**prices[i], "sure": sure} for n, (i, sure) in found.items() if i in prices}

    @property
    def accounts(self):
        return [e.runtime_data for e in self.hass.config_entries.async_loaded_entries(DOMAIN)]

    @property
    def receipts(self):
        """All receipts, oldest first, each with the name of who bought it."""
        names = {e.unique_id: e.title for e in self.hass.config_entries.async_entries(DOMAIN)}
        changes = {o.get("receipt"): o.get("changes", []) for o in self.saved["orders"].values()}
        return sorted(({**r, "who": names.get(r["account"], ""), "changes": changes.get(k, [])} for k, r in self.saved["receipts"].items()),
                      key=lambda r: r["when"])

    async def async_rebuild(self):
        self.products = await self.hass.async_add_executor_job(
            build, self.receipts, dict(self.saved["aliases"]), list(self.saved["variable"]), self.catalog,
            dict(self.saved["picked"]), self.matches)
        self._tell()

    def _tell(self):
        """Have the cards load again."""
        self.updated = dt_util.utcnow().isoformat()
        for e in self.hass.config_entries.async_entries(DOMAIN):  # also one that is still loading
            if c := getattr(e, "runtime_data", None):
                c.async_update_listeners()

    async def async_catalog(self, account):
        """Weekly copy of the public catalog. Product search is optional, so failures only log."""
        try:
            async with self._lock:
                cached = await self._catalog_store.async_load()
                now = dt_util.utcnow().timestamp()
                if not cached or now - cached["at"] > CATALOG_AGE:
                    try:
                        if rows := await fetch_catalog(async_get_clientsession(self.hass)):
                            cached = {"at": now, "rows": rows}
                            await self._catalog_store.async_save(cached)
                    except ApiError as e:
                        _LOGGER.warning("Bonpreu catalog not updated: %s", e)
                if cached:
                    self.catalog = await self.hass.async_add_executor_job(Catalog, cached["rows"])
            await self.async_rebuild()
            await self.async_orders(account)
            await self.async_match()
        except Exception:  # noqa: BLE001 - background task
            _LOGGER.exception("Bonpreu catalog failed")

    @property
    def matches(self):
        """Receipt names we know the product of. The shipped list helps where this home's own prices leave doubt."""
        found = self.known | {n: m for n, m in self.saved["matches"].items() if m.get("sure") or n not in self.known}
        ordered = {}
        for order in sorted(self.saved["orders"].values(), key=lambda o: o["day"]):
            for n, p in order["products"].items():  # two products under one name: the latest, as a guess
                ordered[n] = {**p, "sure": ordered.get(n, {}).get("sure", True) and ordered.get(n, p)["id"] == p["id"]}
        return found | ordered

    async def async_orders(self, c):
        """Account c's online orders say exactly which products their receipts hold."""
        new, recent = False, str(dt_util.now().date() - timedelta(days=30))
        try:
            orders = await c.cart.orders() if c.cart else []
        except (ApiError, AuthError) as e:
            _LOGGER.warning("Bonpreu orders not available: %s", e)
            return
        for o in orders:
            old = self.saved["orders"].get(o["id"], {})
            if "changes" in old and o["day"] < recent:  # later, nothing gets returned any more
                continue
            rid = old.get("receipt") or next((k for k, r in self.saved["receipts"].items() if r["ok"] and r["when"][:10] == o["day"]
                                              and abs(r["total"] - o["total"]) < 0.011), None)
            if rid not in self.saved["receipts"]:
                continue
            try:
                bought, changes = await c.cart.order(o["id"])
            except (ApiError, AuthError) as e:
                _LOGGER.warning("A Bonpreu order is not available: %s", e)
                continue
            found = matching.from_order(self.saved["receipts"][rid]["items"], bought)
            order = {"account": c.config_entry.unique_id, "day": o["day"], "receipt": rid, "changes": changes, "products": {
                **old.get("products", {}), **{n: {"id": p["id"], "name": p["name"]} for n, p in found.items()}}}
            if order != old:
                self.saved["orders"][o["id"]] = order
                new = True
        if new:
            await self.async_save()
            await self.async_rebuild()

    async def async_match(self):
        """Find out which shop product each receipt name is. Once sure, it stays."""
        matches = self.saved["matches"]
        paid = {f"{n} (kg)" if p["name"].endswith(" (kg)") else n: p["price"] for p in self.products for n in p["receipt_names"]}
        todo = {n: price for n, price in paid.items() if not matches.get(n, {}).get("sure")}

        def look_up():
            return {n: matching.candidates(n, self.catalog) for n in todo}

        ids = await self.hass.async_add_executor_job(look_up)
        shop = await self.async_prices([i for found in ids.values() for i in found])
        if not shop:
            return
        for n, price in todo.items():
            hit, sure = matching.choose(n, price, ids[n], self.catalog, shop)
            matches[n] = {"id": hit["id"], "name": hit["name"], "sure": sure} if hit else {"id": ""}
        await self.async_save()
        await self.async_rebuild()

    async def async_merge(self, name, into):
        """Treat receipt name(s) of `name` as product `into`."""
        target = into.removesuffix(" (kg)")
        for p in self.products:
            if p["name"] == name:
                for n in p["receipt_names"]:
                    self.saved["aliases"][n] = target
        self.saved["aliases"].pop(target, None)
        await self.async_save()
        await self.async_rebuild()

    async def async_variable(self, name, on):
        v = set(self.saved["variable"])
        if on:
            v.add(name)
        else:  # whichever of its names it was ticked under
            v -= {name, *(f"{n}{kg}" for p in self.products if p["name"] == name for n in p["receipt_names"] for kg in ("", " (kg)"))}
        self.saved["variable"] = sorted(v)
        await self.async_save()
        await self.async_rebuild()

    async def async_forget(self, account, last):
        """An account was removed: drop its receipts, or everything if nobody is left."""
        await self.async_load()
        if last:
            await self._store.async_remove()
            await self._catalog_store.async_remove()
            self.hass.data.pop(DOMAIN, None)
            return
        for what in ("receipts", "orders"):
            self.saved[what] = {k: r for k, r in self.saved[what].items() if r["account"] != account}
        await self.async_save()
        await self.async_rebuild()
