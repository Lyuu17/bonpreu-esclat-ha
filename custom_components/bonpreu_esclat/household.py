"""What all Bonpreu accounts share: receipts, products and the shop catalog."""
from __future__ import annotations

import asyncio
import logging

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .catalog import Catalog
from .const import DOMAIN
from .errors import ApiError
from .products import build
from .shop import fetch_catalog

_LOGGER = logging.getLogger(__name__)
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
        self.catalog = Catalog([])
        self.saved = {"receipts": {}, "aliases": {}, "variable": []}
        self._store = Store(hass, 1, DOMAIN)
        self._catalog_store = Store(hass, 1, f"{DOMAIN}.catalog")
        self._lock = asyncio.Lock()
        self._loaded = False

    async def async_load(self):
        async with self._lock:
            if not self._loaded:
                self.saved.update(await self._store.async_load() or {})
                self._loaded = True

    async def async_save(self):
        await self._store.async_save(self.saved)

    @property
    def accounts(self):
        return [e.runtime_data for e in self.hass.config_entries.async_loaded_entries(DOMAIN)]

    @property
    def receipts(self):
        """All receipts, oldest first, each with the name of who bought it."""
        names = {e.unique_id: e.title for e in self.hass.config_entries.async_entries(DOMAIN)}
        return sorted(({**r, "who": names.get(r["account"], "")} for r in self.saved["receipts"].values()),
                      key=lambda r: r["when"])

    async def async_rebuild(self):
        self.products = await self.hass.async_add_executor_job(
            build, self.receipts, dict(self.saved["aliases"]), list(self.saved["variable"]), self.catalog)
        for c in self.accounts:
            c.async_update_listeners()

    async def async_catalog(self):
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
        except Exception:  # noqa: BLE001 - background task
            _LOGGER.exception("Bonpreu catalog failed")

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
        (v.add if on else v.discard)(name)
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
        self.saved["receipts"] = {k: r for k, r in self.saved["receipts"].items() if r["account"] != account}
        await self.async_save()
        await self.async_rebuild()
