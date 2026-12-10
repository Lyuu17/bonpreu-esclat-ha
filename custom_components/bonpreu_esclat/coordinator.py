"""Fetches the receipts of one Bonpreu account every few hours."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging

import aiohttp

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import ocr
from .client import Client
from .const import PARSER
from .errors import ApiError, AuthError
from .household import get_household
from .online import Cart
from .parse import parse

_LOGGER = logging.getLogger(__name__)


def read_receipt(jpeg):
    return parse(ocr.read_lines(jpeg))


class Coordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"Bonpreu Esclat {entry.title}",
                         update_interval=timedelta(hours=6))
        # no cookies: they could mix up two accounts
        session = async_create_clientsession(hass, cookie_jar=aiohttp.DummyCookieJar())
        self.client = Client(session, entry.data["refresh_token"], self._save_token)
        self.household = get_household(hass)
        self.cart = None

    def _save_token(self, token):
        self.hass.config_entries.async_update_entry(
            self.config_entry, data={**self.config_entry.data, "refresh_token": token})

    async def async_setup_cart(self):
        if token := self.config_entry.data.get("shop_token"):
            self.cart = Cart(await self.household.async_online(), token, lambda t: self.hass.config_entries.async_update_entry(
                self.config_entry, data={**self.config_entry.data, "shop_token": t}))

    async def _async_update_data(self):
        try:
            for t in await self.client.purchases():
                try:
                    await self._add_receipt(t)
                except (KeyError, TypeError, ValueError) as e:  # one odd purchase must not block the others
                    _LOGGER.warning("A purchase could not be read: %r", e)
        except AuthError as e:
            raise ConfigEntryAuthFailed(str(e)) from e
        except ApiError as e:
            raise UpdateFailed(str(e)) from e
        await self.household.async_rebuild()
        self.config_entry.async_create_background_task(
            self.hass, self.household.async_catalog(self), "bonpreu_esclat catalog")

    async def _add_receipt(self, t):
        receipts = self.household.saved["receipts"]
        rid = "-".join(str(t[k]) for k in ("storeId", "posDateTime", "posId", "transId"))
        old = receipts.get(rid)  # people who share a card get the same receipts: the first account keeps them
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
        self.household.saved["receipts"][rid] = {
            "account": self.config_entry.unique_id, "when": t["startDateTime"], "store": t.get("storeName", ""),
            "total": paid, "discount": r["discount"], "service": r["service"], "items": r["items"],
            "ok": ok, "parser": PARSER}
        await self.household.async_save()
        await asyncio.sleep(0.5)
