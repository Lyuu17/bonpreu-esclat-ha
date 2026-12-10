"""Reads one account's receipts from Bonpreu's app server."""
from __future__ import annotations

import base64
import json
from urllib.parse import quote

import aiohttp

from . import const
from .errors import ApiError, AuthError

TIMEOUT = aiohttp.ClientTimeout(total=60)
HEADERS = {"BPAPP": "15", "appVersion": "5.11.0", "INFO": "Home Assistant", "Accept": "application/json"}


class Client:
    def __init__(self, session, refresh_token, save_token):
        self._session, self._refresh, self._save, self._access = session, refresh_token, save_token, None

    async def login(self):
        data = {"grant_type": "refresh_token", "client_id": const.CLIENT_ID, "refresh_token": self._refresh}
        try:
            async with self._session.post(f"{const.OIDC}/token", data=data, timeout=TIMEOUT) as r:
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

    def account(self):
        """(id, first name) of whoever signed in."""
        try:
            body = json.loads(base64.urlsafe_b64decode(self._access.split(".")[1] + "=="))
            return body["sub"], body.get("given_name") or body.get("name") or "Bonpreu"
        except (ValueError, KeyError, IndexError) as e:
            raise ApiError("unexpected token") from e

    async def _get(self, path):
        for attempt in (0, 1):
            if not self._access:
                await self.login()
            try:
                async with self._session.get(const.API + path, timeout=TIMEOUT,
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
        if not isinstance(data, dict) or not isinstance(data.get("details"), list):
            raise ApiError("receipts not understood")
        # the list also holds wallet refunds and donations: those have no store
        return [t for t in data["details"] if t.get("totalAmount") and t.get("storeId") != "0"]

    async def ticket(self, t) -> bytes:
        keys = ("storeId", "posDateTime", "posId", "transId", "startDateTime")
        data = await self._get("/loyalty/transactions/ticket/" + "/".join(quote(str(t[k]), safe="") for k in keys))
        try:
            return base64.b64decode(data)
        except (ValueError, TypeError) as e:
            raise ApiError("ticket is not an image") from e
