"""Signs in to Bonpreu the way its apps do: email, password and the emailed PIN."""
from __future__ import annotations

import base64
import hashlib
import html
import re
import secrets
from urllib.parse import parse_qs, urljoin, urlsplit

import aiohttp

from . import const
from .errors import ApiError, AuthError, CaptchaError
from .online import state_matches

TIMEOUT = aiohttp.ClientTimeout(total=60)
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
    if not action.startswith(const.REALM):
        return None
    hidden = {attr(t, "name"): attr(t, "value") for t in re.findall(r"<input\b[^>]*>", form[0]) if attr(t, "type") == "hidden"}
    return action, hidden


def read_query(url):
    return parse_qs(urlsplit(url).query.replace("+", "%2B"))  # codes may hold a real plus sign


class SignIn:
    """`session` needs its own cookie jar.

    start() gives a refresh token for the receipts; shop() then gives a code for the online shop, usually without
    asking anything again. Either returns None when Bonpreu wants the PIN it just emailed: pin() carries on from there.
    Email, password and PIN only go to Bonpreu's login pages and are never kept or logged.
    """

    def __init__(self, session):
        self._session, self._pin_form, self._shop_state = session, None, None
        self._verifier, self._state = secrets.token_urlsafe(64), secrets.token_urlsafe(16)

    async def start(self, email, password):
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self._verifier.encode()).digest()).rstrip(b"=").decode()
        try:
            async with self._session.get(f"{const.OIDC}/auth", timeout=TIMEOUT, params={
                    "client_id": const.CLIENT_ID, "redirect_uri": const.REDIRECT, "response_type": "code", "state": self._state,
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
        return await self._walk("POST", url, {**fields, "username": email, "password": password, "login": ""})

    async def shop(self, url, state):
        self._shop_state = state
        if not url.startswith(const.SHOP_WEB):
            raise ApiError("shop sign-in moved")
        return await self._walk("GET", url)

    async def pin(self, code):
        url, fields = self._pin_form
        return await self._walk("POST", url, {**fields, "code": code}, is_pin=True)

    async def _walk(self, method, url, data=None, is_pin=False):
        """Follow Bonpreu's pages until they hand control back to the app, or ask for something."""
        shop = self._shop_state is not None
        end = const.SHOP_REDIRECT if shop else const.REDIRECT
        allowed = (const.REALM, const.SHOP_WEB) if shop else (const.REALM,)
        try:
            for _ in range(12):
                async with self._session.request(method, url, data=data, timeout=TIMEOUT, allow_redirects=False) as r:
                    r.raise_for_status()
                    target, page = r.headers.get("Location", ""), await r.text()
                target = urljoin(url, target) if target else ""
                if not target and shop and (m := re.search(re.escape(end) + r"\?[^\"'\s<]+", page)):
                    target = html.unescape(m[0])
                if not target and shop and urlsplit(url).path.endswith("/sso-login"):
                    target = urlsplit(url)._replace(path=urlsplit(url).path + "/auth").geturl()
                if not target:
                    break
                if target.startswith(end):
                    return await self._handed_back(read_query(target))
                if not target.startswith(allowed):
                    raise ApiError("sign-in needs an extra step in a browser")
                method, url, data = "GET", target, None
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError) as e:
            at = urlsplit(url)
            raise ApiError(f"sign-in: {getattr(e, 'status', '') or type(e).__name__} at {at.netloc}{at.path}") from None
        if form := read_form(page, url, PIN_FORM):
            self._pin_form = form
            if is_pin:
                raise AuthError("PIN rejected")
            return None
        if (form := read_form(page, url, LOGIN_FORM)) and not is_pin and not shop:
            if form[1].get("bp-recaptcha-required") == "true":
                raise CaptchaError
            raise AuthError("sign-in rejected")
        raise ApiError(f"sign-in stopped at {urlsplit(url).netloc}{urlsplit(url).path}")

    async def _handed_back(self, query):
        state, code = query.get("state", [""])[0], query.get("code", [""])[0]
        sent = self._shop_state
        if not code or not (state_matches(sent, state) if sent is not None else state == self._state):
            raise ApiError("sign-in rejected by Bonpreu")
        if sent is not None:
            return code
        async with self._session.post(f"{const.OIDC}/token", timeout=TIMEOUT, data={
                "grant_type": "authorization_code", "client_id": const.CLIENT_ID, "code": code,
                "redirect_uri": const.REDIRECT, "code_verifier": self._verifier}) as r:
            r.raise_for_status()
            return (await r.json())["refresh_token"]
