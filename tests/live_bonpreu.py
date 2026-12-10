"""Weekly look at the real Bonpreu, without signing in: fails when they change something the integration relies on."""
import asyncio
import pathlib
import sys

import aiohttp

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "bonpreu_esclat"))
import client  # noqa: E402


async def page(session, url, **params):
    async with session.get(url, params=params, timeout=client.TIMEOUT) as r:
        if r.status in (403, 429) or r.status >= 500:
            print(f"::warning::could not check {url}: HTTP {r.status}")  # blocked or down is not a change
            return None
        assert r.status == 200, f"{url} changed: HTTP {r.status}"
        return await r.text()


async def main():
    async with aiohttp.ClientSession() as s:
        login = await page(s, f"{client.OIDC}/auth", client_id="appMobileNew", redirect_uri=client.REDIRECT,
                           response_type="code", scope="openid email profile offline_access", state="x",
                           code_challenge="E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM", code_challenge_method="S256")
        if login is not None:
            form = client.read_form(login, client.REALM, client.LOGIN_FORM)
            assert form, "sign-in form changed"
            assert 'name="username"' in login and 'name="password"' in login, "sign-in fields changed"
        catalog = await page(s, client.SITEMAP)
        if catalog is not None:
            assert len(client.parse_sitemap(catalog)) > 1000, "catalog changed"
    print("bonpreu ok")


asyncio.run(main())
