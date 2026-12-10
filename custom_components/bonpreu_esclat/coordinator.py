from __future__ import annotations

import asyncio
from datetime import timedelta
import logging

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import ocr
from .client import ApiError, AuthError, Client
from .const import DOMAIN, PARSER
from .parse import parse
from .products import Catalog, build

_LOGGER = logging.getLogger(__name__)
CATALOG_AGE = 7 * 86400


def read_receipt(jpeg):
    return parse(ocr.read_lines(jpeg))


class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, config_entry=entry, name="Bonpreu Esclat", update_interval=timedelta(hours=6))
        self.client = Client(async_get_clientsession(hass), entry.data["refresh_token"], self._save_token)
        self._store = Store(hass, 1, DOMAIN)
        self._catalog_store = Store(hass, 1, f"{DOMAIN}.catalog")
        self.catalog = Catalog([])
        self.saved = {"receipts": {}, "aliases": {}, "variable": []}

    def _save_token(self, token):
        self.hass.config_entries.async_update_entry(
            self.config_entry, data={**self.config_entry.data, "refresh_token": token})

    async def async_load(self):
        self.saved.update(await self._store.async_load() or {})

    async def async_catalog(self):
        """Weekly copy of the public catalog. Product search is optional, so failures only log."""
        try:
            cached = await self._catalog_store.async_load()
            now = dt_util.utcnow().timestamp()
            if not cached or now - cached["at"] > CATALOG_AGE:
                try:
                    if rows := await self.client.catalog():
                        cached = {"at": now, "rows": rows}
                        await self._catalog_store.async_save(cached)
                except ApiError as e:
                    _LOGGER.warning("Bonpreu catalog not updated: %s", e)
            if cached:
                self.catalog = await self.hass.async_add_executor_job(Catalog, cached["rows"])
                await self.async_rebuild()
        except Exception:  # noqa: BLE001 - background task
            _LOGGER.exception("Bonpreu catalog failed")

    async def _async_update_data(self):
        try:
            for t in await self.client.purchases():
                await self._add_receipt(t)
        except AuthError as e:
            raise ConfigEntryAuthFailed(str(e)) from e
        except ApiError as e:
            raise UpdateFailed(str(e)) from e
        self.config_entry.async_create_background_task(self.hass, self.async_catalog(), "bonpreu_esclat catalog")
        return await self._products()

    async def _add_receipt(self, t):
        rid = "-".join(str(t[k]) for k in ("storeId", "posDateTime", "posId", "transId"))
        old = self.saved["receipts"].get(rid)
        if old and (old["ok"] or old["parser"] == PARSER):
            return
        try:
            jpeg = await self.client.ticket(t)
        except ApiError as e:  # one missing ticket must not block the others; next poll retries
            _LOGGER.warning("Receipt of %s not downloaded: %s", t["posDateTime"], e)
            return
        try:
            r = await self.hass.async_add_executor_job(read_receipt, jpeg)
        except (ValueError, OSError) as e:
            _LOGGER.warning("Receipt of %s not readable: %s", t["posDateTime"], e)
            r = {"items": [], "service": 0, "discount": 0, "total": None, "ok": False}
        paid = round(float(t["totalAmount"]), 2)
        ok = r["ok"] and abs(r["total"] - paid) < 0.011
        if not ok:
            _LOGGER.warning("Receipt of %s does not add up, kept out of price history", t["posDateTime"])
        # the image itself holds card details: only the parsed lines are saved
        self.saved["receipts"][rid] = {"when": t["startDateTime"], "store": t.get("storeName", ""), "total": paid,
                                       "discount": r["discount"], "service": r["service"], "items": r["items"],
                                       "ok": ok, "parser": PARSER}
        await self._store.async_save(self.saved)
        await asyncio.sleep(0.5)

    async def _products(self):
        s = self.saved
        return await self.hass.async_add_executor_job(
            build, dict(s["receipts"]), dict(s["aliases"]), list(s["variable"]), self.catalog)

    async def async_rebuild(self):
        self.async_set_updated_data(await self._products())

    async def async_merge(self, name, into):
        """Treat receipt name(s) of `name` as product `into`."""
        target = into.removesuffix(" (kg)")
        for p in self.data:
            if p["name"] == name:
                for n in p["receipt_names"]:
                    self.saved["aliases"][n] = target
        self.saved["aliases"].pop(target, None)
        await self._store.async_save(self.saved)
        await self.async_rebuild()

    async def async_variable(self, name, on):
        v = set(self.saved["variable"])
        (v.add if on else v.discard)(name)
        self.saved["variable"] = sorted(v)
        await self._store.async_save(self.saved)
        await self.async_rebuild()
