"""Bonpreu app API (receipts) and the public online-shop catalog."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import html
import re
import secrets
from urllib.parse import parse_qs, quote, urljoin, urlsplit

import aiohttp

REALM = "https://app.bonpreu.cat/keycloak/realms/bonpreu/"
OIDC = f"{REALM}protocol/openid-connect"
TOKEN_URL = f"{OIDC}/token"
REDIRECT = "cat.bonpreuesclat://oauth/callback"
API = "https://app.bonpreu.cat/api"
SHOP = "https://www.compraonline.bonpreuesclat.cat"
SITEMAP = f"{SHOP}/sitemaps/sitemap-products-part1.xml"
TIMEOUT = aiohttp.ClientTimeout(total=60)
HEADERS = {"BPAPP": "15", "appVersion": "5.11.0", "INFO": "Home Assistant", "Accept": "application/json"}


class AuthError(Exception):
    """The refresh token no longer works."""


class ApiError(Exception):
    """Bonpreu could not be reached or answered something unexpected."""


class CaptchaError(Exception):
    """Bonpreu wants a captcha: only a browser sign-in works."""


LOGIN_FORM, PIN_FORM = "kc-form-login", "kc-email-totp-code-login-form"


def read_form(page, base, form_id):
    """(action url, hidden fields) of a sign-in form, or None. Refuses any form that posts outside Bonpreu's login."""
    form = re.search(rf'<form\b[^>]*id="{form_id}"[^>]*>.*?</form>', page, re.S)
    if not form:
        return None

    def attr(tag, name):
        m = re.search(rf'\s{name}="([^"]*)"', tag)
        return html.unescape(m[1]) if m else ""

    action = urljoin(base, attr(form[0].split(">", 1)[0], "action"))
    if not action.startswith(REALM):
        return None
    hidden = {attr(t, "name"): attr(t, "value") for t in re.findall(r"<input\b[^>]*>", form[0]) if attr(t, "type") == "hidden"}
    return action, hidden


class SignIn:
    """Signs in like the app does. `session` needs its own cookie jar.

    start() and pin() return a refresh token, or None when Bonpreu wants the PIN it just emailed.
    Email, password and PIN only go to Bonpreu's login pages and are never kept or logged.
    """

    def __init__(self, session):
        self._session, self._pin_form = session, None
        self._verifier, self._state = secrets.token_urlsafe(64), secrets.token_urlsafe(16)

    async def start(self, email, password):
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self._verifier.encode()).digest()).rstrip(b"=").decode()
        try:
            async with self._session.get(f"{OIDC}/auth", timeout=TIMEOUT, params={
                    "client_id": "appMobileNew", "redirect_uri": REDIRECT, "response_type": "code", "state": self._state,
                    "scope": "openid email profile offline_access", "code_challenge": challenge,
                    "code_challenge_method": "S256"}) as r:
                r.raise_for_status()
                form = read_form(await r.text(), str(r.url), LOGIN_FORM)
        except (aiohttp.ClientError, TimeoutError, ValueError) as e:
            raise ApiError(f"sign-in: {type(e).__name__}") from None
        if not form:
            raise ApiError("sign-in page changed")
        url, fields = form
        if fields.get("bp-recaptcha-required") == "true":
            raise CaptchaError
        return await self._submit(url, {**fields, "username": email, "password": password, "login": ""})

    async def pin(self, code):
        url, fields = self._pin_form
        return await self._submit(url, {**fields, "code": code}, is_pin=True)

    async def _submit(self, url, data, is_pin=False):
        method = "POST"
        try:
            for _ in range(6):
                async with self._session.request(method, url, data=data, timeout=TIMEOUT, allow_redirects=False) as r:
                    r.raise_for_status()
                    target, page = r.headers.get("Location", ""), await r.text()
                if not target:
                    break
                target = urljoin(url, target)
                if target.startswith(REDIRECT):
                    return await self._exchange(parse_qs(urlsplit(target).query))
                if not target.startswith(REALM):
                    raise ApiError("sign-in needs an extra step in a browser")
                method, url, data = "GET", target, None
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError) as e:
            raise ApiError(f"sign-in: {type(e).__name__}") from None
        if form := read_form(page, url, PIN_FORM):
            self._pin_form = form
            if is_pin:
                raise AuthError("PIN rejected")
            return None
        if (form := read_form(page, url, LOGIN_FORM)) and not is_pin:
            if form[1].get("bp-recaptcha-required") == "true":
                raise CaptchaError
            raise AuthError("sign-in rejected")
        raise ApiError("sign-in needs an extra step in a browser")

    async def _exchange(self, query):
        if query.get("state") != [self._state] or "code" not in query:
            raise ApiError("sign-in rejected by Bonpreu")
        async with self._session.post(TOKEN_URL, timeout=TIMEOUT, data={
                "grant_type": "authorization_code", "client_id": "appMobileNew", "code": query["code"][0],
                "redirect_uri": REDIRECT, "code_verifier": self._verifier}) as r:
            r.raise_for_status()
            return (await r.json())["refresh_token"]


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
