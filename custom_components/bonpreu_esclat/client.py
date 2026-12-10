"""Bonpreu app API (receipts) and the public online-shop catalog."""
from __future__ import annotations

import asyncio
import base64
import html
import re
from urllib.parse import quote

import aiohttp

TOKEN_URL = "https://app.bonpreu.cat/keycloak/realms/bonpreu/protocol/openid-connect/token"
API = "https://app.bonpreu.cat/api"
SHOP = "https://www.compraonline.bonpreuesclat.cat"
SITEMAP = f"{SHOP}/sitemaps/sitemap-products-part1.xml"
TIMEOUT = aiohttp.ClientTimeout(total=60)
HEADERS = {"BPAPP": "15", "appVersion": "5.11.0", "INFO": "Home Assistant", "Accept": "application/json"}


class AuthError(Exception):
    """The refresh token no longer works."""


class ApiError(Exception):
    """Bonpreu could not be reached or answered something unexpected."""


class Client:
    def __init__(self, session, refresh_token, save_token):
        self._session, self._refresh, self._save, self._access = session, refresh_token, save_token, None

    async def login(self):
        data = {"grant_type": "refresh_token", "client_id": "appMobileNew", "refresh_token": self._refresh}
        try:
            async with self._session.post(TOKEN_URL, data=data, timeout=TIMEOUT) as r:
                if r.status in (400, 401):
                    raise AuthError("sign-in rejected")
                r.raise_for_status()
                tok = await r.json()
            self._access = tok["access_token"]
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError) as e:
            raise ApiError(f"sign-in: {type(e).__name__}") from e
        # Bonpreu hands out a new refresh token on every use: keep it
        if tok.get("refresh_token") and tok["refresh_token"] != self._refresh:
            self._refresh = tok["refresh_token"]
            self._save(self._refresh)

    async def _get(self, path):
        for attempt in (0, 1):
            if not self._access:
                await self.login()
            try:
                async with self._session.get(API + path, timeout=TIMEOUT,
                                             headers=HEADERS | {"Authorization": f"Bearer {self._access}"}) as r:
                    if r.status == 401 and not attempt:
                        self._access = None
                        continue
                    if r.status == 401:
                        raise AuthError("unauthorized")
                    if r.status != 200:
                        raise ApiError(f"HTTP {r.status}")
                    return (await r.json())["responseData"]
            except (aiohttp.ClientError, TimeoutError, ValueError, KeyError) as e:
                raise ApiError(type(e).__name__) from e

    async def purchases(self):
        data = await self._get("/loyalty/transactions?onlyFuelTransactions=false&showDonations=true")
        # the list also holds wallet refunds and donations: those have no store
        return [t for t in data["details"] if t.get("totalAmount") and t.get("storeId") != "0"]

    async def ticket(self, t) -> bytes:
        keys = ("storeId", "posDateTime", "posId", "transId", "startDateTime")
        data = await self._get("/loyalty/transactions/ticket/" + "/".join(quote(str(t[k]), safe="") for k in keys))
        try:
            return base64.b64decode(data)
        except (ValueError, TypeError) as e:
            raise ApiError("ticket is not an image") from e

    async def _shop(self, url) -> str:
        try:
            async with self._session.get(url, timeout=TIMEOUT) as r:
                r.raise_for_status()
                return await r.text()
        except (aiohttp.ClientError, TimeoutError) as e:
            raise ApiError(f"shop: {type(e).__name__}") from e

    async def catalog(self) -> list[list[str]]:
        """[[slug, product id, image url], ...]"""
        text = await self._shop(SITEMAP)
        return await asyncio.get_running_loop().run_in_executor(None, parse_sitemap, text)


def parse_sitemap(text):
    out = []
    for block in text.split("<url>")[1:]:
        m = re.search(r"<loc>[^<]*/products/([^/<]+)/(\d+)</loc>", block)
        if m:
            img = re.search(r"<image:loc>(https://[^<]+)</image:loc>", block)
            out.append([html.unescape(m[1]), m[2], html.unescape(img[1]) if img else ""])
    return out
