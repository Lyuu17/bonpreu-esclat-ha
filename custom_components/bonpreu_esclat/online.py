"""Bonpreu's online shop, through the server its supermarket app uses: prices, offers and the cart.

How to talk to it was learned from https://github.com/aleixsb/bonpreu-ha (MIT).
It can only put things in a cart. Nothing here can place or pay for an order.
"""
from __future__ import annotations

import asyncio
import base64
import time
from urllib.parse import quote, urlencode
import uuid

import aiohttp

from . import const
from .errors import ApiError, AuthError

TIMEOUT = aiohttp.ClientTimeout(total=30)
PRICE_AGE = 3600
BATCH = 60


def read_product(p):
    return {"id": p["retailerProductId"], "name": " ".join(p["description"].split()), "price": float(p["price"]["each"]["amount"]),
            "unit": float(p["price"].get("unit", {}).get("amount", {}).get("amount", 0)),
            "size": p.get("size") or "", "per": p["price"].get("per", ""), "available": bool(p.get("available", True)),
            "offers": [{"id": o["promotionId"], "text": o["description"]} for o in p.get("promotions") or []]}


def read_products(items):
    """The readable ones: one odd product must not hide the others."""
    out = []
    for p in items:
        try:
            out.append(read_product(p))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    if items and not out:
        raise ValueError("no readable products")
    return out


def read_cart(data):
    """{product id: quantity}. The same product may show up in several places of the answer: count it once."""
    found = {}
    if isinstance(data, dict):
        product = data.get("product") if isinstance(data.get("product"), dict) else {}
        pid, qty = data.get("retailerProductId") or product.get("retailerProductId"), data.get("quantity")
        if pid and isinstance(qty, (int, float)) and qty > 0:
            found[str(pid)] = qty
    for child in data.values() if isinstance(data, dict) else data if isinstance(data, list) else ():
        for pid, qty in read_cart(child).items():
            found[pid] = max(qty, found.get(pid, 0))
    return found


def read_total(data):
    """What Bonpreu would charge for the cart, with its offers, or None."""
    if isinstance(data, dict):
        price = data.get("itemPriceAfterPromos")
        try:
            return float(price["amount"] if isinstance(price, dict) else price)
        except (KeyError, TypeError, ValueError):
            pass
    for child in data.values() if isinstance(data, dict) else data if isinstance(data, list) else ():
        if (total := read_total(child)) is not None:
            return total
    return None


def read_order(data):
    """(what was delivered, what is not as ordered). Products are {id, name, qty, price}."""
    def read(p):
        return {"id": p["retailerProductId"], "name": " ".join(p["name"].split()), "qty": p["quantity"],
                "price": round(float(p["prices"]["retail"]["amount"]) / p["quantity"], 2)}

    try:
        groups, bought, changes = data["groupedProducts"], [], []
        for p in groups["products"] + groups.get("substitutes", []):
            if not p["quantity"]:
                continue
            if not p.get("substitutes"):
                bought.append(read(p))
                continue
            came = [read(s) for s in p["substitutes"] if s.get("status") == "ACCEPTED" and s["quantity"]]
            bought += came
            changes.append({"what": "replaced" if came else "missing", "ordered": read(p), "came": came})
        for group, what in (("missings", "missing"), ("returns", "returned")):
            changes += [{"what": what, "ordered": read(p), "came": []} for p in groups.get(group, []) if p["quantity"]]
        return bought, changes
    except (KeyError, TypeError, ValueError) as e:
        raise ApiError(f"order not understood: {e!r}") from e


class Online:
    """Prices and offers need no account, only a registered device."""

    def __init__(self, session, device, save_device):
        self._session, self._device, self._save = session, device, save_device
        self._lock = asyncio.Lock()
        self._prices = {}

    async def call(self, method, path, token="", **kw):
        headers = {"Accept": "application/json,*/*", "x-api-key": const.SHOP_KEY, "BannerId": const.SHOP_BANNER,
                   "Accept-Language": "ca-ES", "Ecom-Request-Source-Version": "home-assistant",
                   "Authorization": f"token:{quote(token, safe='')}" if token else ""}
        try:
            async with self._session.request(method, const.SHOP_API + path, headers=headers, timeout=TIMEOUT, **kw) as r:
                if r.status == 401:
                    raise AuthError("unauthorized")
                if r.status == 404:
                    return None
                r.raise_for_status()
                return await r.json(content_type=None) if r.status != 201 else {}
        except (aiohttp.ClientError, TimeoutError, ValueError) as e:
            raise ApiError(f"shop: {getattr(e, 'status', '') or type(e).__name__}") from None

    async def device(self, renew=False):
        async with self._lock:
            if renew or not self._device.get("token"):
                self._device.setdefault("id", str(uuid.uuid4()))
                path = f"v1/mobileDevice/{self._device['id']}"
                if not (got := await self.call("GET", path)):
                    await self.call("PUT", path, data={"deviceModel": "Home Assistant"})
                    got = await self.call("GET", path)
                if not (got or {}).get("token"):
                    raise ApiError("shop: no device token")
                self._device["token"] = got["token"]
                await self._save()
            return self._device["token"]

    async def as_device(self, method, path, **kw):
        try:
            return await self.call(method, path, await self.device(), **kw)
        except AuthError:
            return await self.call(method, path, await self.device(renew=True), **kw)

    async def prices(self, ids):
        """{product id: today's price and offers}"""
        now = time.monotonic()
        old = [i for i in dict.fromkeys(ids) if now - self._prices.get(i, (-PRICE_AGE,))[0] >= PRICE_AGE]
        for n in range(0, len(old), BATCH):
            got = await self.as_device("PUT", "v1/products", json=old[n : n + BATCH])
            try:
                for p in read_products(got["items"]):
                    self._prices[p["id"]] = (now, p)
            except (KeyError, TypeError, ValueError) as e:
                raise ApiError("shop: unexpected answer") from e
        return {i: self._prices[i][1] for i in ids if i in self._prices}

    async def search(self, query):
        """What the shop's own search finds, best first, without its advertisements."""
        got = await self.as_device("GET", "v4/products/search", params={
            "q": query, "screenSize": "S", "maxProductsToDecorate": 30, "maxPageSize": 30, "includeAdditionalPageInfo": "false"})
        try:
            found = read_products([p["product"] for g in got["productGroups"] if g.get("type") != "featured"
                                   for p in g["products"] if p.get("product")])
        except (KeyError, TypeError, ValueError) as e:
            raise ApiError("shop: unexpected answer") from e
        return list({p["id"]: p for p in found}.values())

    # --- signing in (sign_in.py does the pages in between) ---
    async def sign_in_url(self):
        got = await self.as_device("GET", "v1/authorize/uris")
        try:
            return f"{got['authenticationUri']}&{urlencode({'redirect_uri': const.SHOP_REDIRECT})}", got["state"]
        except (KeyError, TypeError) as e:
            raise ApiError("shop: unexpected answer") from e

    async def exchange(self, code):
        """Refresh token for a sign-in code."""
        got = await self.as_device("POST", "v1/authorize", json={
            "authorizationCode": code, "redirectUri": const.SHOP_REDIRECT})
        if not (got or {}).get("refreshToken"):
            raise ApiError("shop: no token")
        return got["refreshToken"]


def state_matches(sent, received):
    """The shop hands our state back wrapped: mobile_<base64 address>_<base64 state>_<uuid>."""
    return bool(sent) and (received == sent or base64.b64encode(sent.encode()).decode().rstrip("=") in received)


class Cart:
    """One person's cart."""

    def __init__(self, online, refresh_token, save_token):
        self._online, self._refresh, self._save, self._access = online, refresh_token, save_token, ""
        self._lock = asyncio.Lock()

    async def _renew(self):
        got = await self._online.as_device("POST", "v1/authorize/refresh", json={"refreshToken": self._refresh})
        if not (got or {}).get("token"):
            raise AuthError("shop sign-in expired")
        self._access = got["token"]
        if got.get("refreshToken") and got["refreshToken"] != self._refresh:
            self._refresh = got["refreshToken"]
            self._save(self._refresh)

    async def _call(self, method, path, **kw):
        if not self._access:
            await self._renew()
        try:
            return await self._online.call(method, path, self._access, **kw)
        except AuthError:
            await self._renew()
            return await self._online.call(method, path, self._access, **kw)

    async def orders(self):
        """Delivered orders: [{id, day, total}]."""
        async with self._lock:
            data = await self._call("GET", "v2/orders/recent")
        try:
            return [{"id": o["id"], "day": o["delivery"]["slot"]["startDate"][:10], "total": float(o["finalPrice"]["amount"])}
                    for o in data["delivered"]]
        except (KeyError, TypeError, ValueError) as e:
            raise ApiError(f"orders not understood: {e!r}") from e

    async def order(self, order_id):
        async with self._lock:
            return read_order(await self._call("GET", f"v2/orders/{quote(order_id, safe='')}"))

    async def _get_cart(self):
        cart = await self._call("GET", "v1/carts/active")
        if not cart:  # taking it for an empty cart would add everything again
            raise ApiError("no cart in the answer")
        return cart

    async def fill(self, wanted):
        """Bring the cart up to `wanted` {product id: quantity}. Never takes anything out, and pressing twice adds nothing."""
        async with self._lock:
            have = read_cart(await self._get_cart())
            missing = {i: n - int(have.get(i, 0)) for i, n in wanted.items() if n > have.get(i, 0)}
            if missing:
                await self._call("POST", "v2/carts/active", json=[
                    {"retailerProductId": i, "delta": n} for i, n in missing.items()])
            after = await self._get_cart()
            have = read_cart(after)
            return {"added": sum(missing.values()), "missing": [i for i, n in wanted.items() if have.get(i, 0) < n],
                    "total": read_total(after)}
