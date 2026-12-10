"""Signs in to Bonpreu the way its app does: email, password and the emailed PIN."""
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
                if target.startswith(const.REDIRECT):
                    return await self._exchange(parse_qs(urlsplit(target).query))
                if not target.startswith(const.REALM):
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
        async with self._session.post(f"{const.OIDC}/token", timeout=TIMEOUT, data={
                "grant_type": "authorization_code", "client_id": const.CLIENT_ID, "code": query["code"][0],
                "redirect_uri": const.REDIRECT, "code_verifier": self._verifier}) as r:
            r.raise_for_status()
            return (await r.json())["refresh_token"]
