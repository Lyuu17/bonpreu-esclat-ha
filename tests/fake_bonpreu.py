"""A pretend Bonpreu server: sign-in with emailed PIN, rotating tokens, receipts and catalog. All data is invented."""
import base64
import hashlib
import io
import pathlib

from aiohttp import web
import numpy as np
from PIL import Image

PORT = 9911
BASE = f"http://localhost:{PORT}/"
APP = "cat.bonpreuesclat://oauth/callback"
GLYPHS = pathlib.Path(__file__).resolve().parent.parent / "custom_components/bonpreu_esclat/glyphs.npz"

RECEIPTS = {
    "101": ([""] * 30 + ["MARCA Arros rodo 1kg              2.00", "MARCA Llet sencera                1.25",
             "Cost de Servei                    3.00", "TOTAL DESCOMPTES: -1.00", "TOTAL:                            5.25"],
            5.25, "2026-01-01"),
    "102": (["POMES", "0.500kg NET X 2.40/kg 1.20", "MARCA Arros rodo 1kg              3.00", "2 unitats x 1.50",
             "TOTAL                             4.20"], 4.20, "2026-01-08"),
    # its lines do not add up to the total
    "103": (["MARCA Arros rodo 1kg              9.00", "TOTAL                             8.00"], 8.00, "2026-01-09"),
}


def draw(lines):
    """A receipt image in Bonpreu's 420 px layout, drawn with the integration's own letters."""
    with np.load(GLYPHS) as z:
        cells, chars = z["cells"], z["chars"]
    img = np.zeros((int(12.09 * (len(lines) + 2)) + 14, 420), np.uint8)
    for row, text in enumerate(lines):
        for col, ch in enumerate(text):
            if ch == " ":
                continue
            own = cells[chars == ord(ch)].astype(float)
            assert len(own), f"no letter {ch!r}"
            cell = own[((own - own.mean(0)) ** 2).sum((1, 2)).argmin()].astype(np.uint8)  # most typical one
            # letters overlap: keep only the middle, as neighbours' edges are part of the saved cell
            y, x = round(1 + 12.09 * row), round(5 + 6.6 * col)
            img[y : y + 14, x : x + 6] = np.maximum(img[y : y + 14, x : x + 6], cell[: img.shape[0] - y, 1:7])
    out = io.BytesIO()
    Image.fromarray(255 - img).save(out, "JPEG", quality=95)
    return out.getvalue()


def html(text):
    return web.Response(text=text, content_type="text/html")


class FakeBonpreu:
    def __init__(self):
        self.password, self.pin, self.captcha, self.ask_pin = "good", "123456", "false", True
        self.refresh, self.access, self.count, self.challenge, self.state = None, None, 0, None, None
        self.downloads = []
        self.images = {i: draw(lines) for i, (lines, _, _) in RECEIPTS.items()}
        self.catalog_down = False

    async def start(self):
        app = web.Application()
        app.add_routes([
            web.get("/realm/oidc/auth", self.auth), web.post("/realm/post", self.post),
            web.get("/realm/pin", self.pin_page), web.post("/realm/pin", self.pin_post),
            web.post("/realm/oidc/token", self.token), web.get("/api/loyalty/transactions", self.transactions),
            web.get("/api/loyalty/transactions/ticket/{store}/{day}/{pos}/{id}/{start}", self.ticket),
            web.get("/sitemap.xml", self.sitemap)])
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        await web.TCPSite(self._runner, "localhost", PORT).start()

    async def stop(self):
        await self._runner.cleanup()

    def point(self, client):
        """Send the integration's requests here."""
        client.REALM, client.OIDC = f"{BASE}realm/", f"{BASE}realm/oidc"
        client.TOKEN_URL, client.API, client.SITEMAP = f"{client.OIDC}/token", f"{BASE}api", f"{BASE}sitemap.xml"

    # --- sign-in -------------------------------------------------------------
    def login_page(self):
        r = html(f'<form id="kc-form-login" action="{BASE}realm/post?a=1&amp;b=2" method="post">\n'
                 f'<input type="hidden" id="r" name="bp-recaptcha-required" value="{self.captcha}" />'
                 '<input type="text" name="username"><input type="password" name="password"></form>')
        r.set_cookie("SESSION", "a.b==")
        return r

    async def auth(self, r):
        q = r.query
        assert q["redirect_uri"] == APP and q["client_id"] == "appMobileNew" and "offline_access" in q["scope"]
        self.challenge, self.state = q["code_challenge"], q["state"]
        return self.login_page()

    async def post(self, r):
        d = await r.post()
        assert "SESSION=a.b==" in r.headers["Cookie"] and r.query["b"] == "2"
        if d["password"] != self.password:
            return self.login_page()
        raise web.HTTPFound("/realm/pin" if self.ask_pin else self.done())

    def done(self):
        return f"{APP}?code=CODE&state={self.state}"

    async def pin_page(self, r):
        return html('<form id="kc-email-totp-code-login-form" class="x" action="/realm/pin?x=1&amp;y=2" method="post">'
                    '<input type="hidden" name="operation" value="verify"/><input type="text" id="code" name="code"/></form>'
                    '<form action="/realm/pin"><input type="hidden" name="operation" value="alternatives"></form>')

    async def pin_post(self, r):
        d = await r.post()
        assert d["operation"] == "verify"
        if d["code"] != self.pin:
            return await self.pin_page(r)
        raise web.HTTPFound(self.done())

    async def token(self, r):
        d = await r.post()
        if d["grant_type"] == "authorization_code":
            sent = base64.urlsafe_b64encode(hashlib.sha256(d["code_verifier"].encode()).digest()).rstrip(b"=").decode()
            assert d["code"] == "CODE" and sent == self.challenge and d["redirect_uri"] == APP
        elif d["refresh_token"] != self.refresh:
            return web.json_response({"error": "invalid_grant"}, status=400)
        self.count += 1
        self.refresh, self.access = f"REFRESH{self.count}", f"ACCESS{self.count}"
        return web.json_response({"access_token": self.access, "refresh_token": self.refresh, "refresh_expires_in": 0})

    # --- app data ------------------------------------------------------------
    def allowed(self, r):
        return r.headers.get("Authorization") == f"Bearer {self.access}"

    async def transactions(self, r):
        if not self.allowed(r):
            return web.json_response({}, status=401)
        rows = [{"totalAmount": total, "storeId": "3996", "posDateTime": day, "posId": "1", "transId": i,
                 "startDateTime": f"{day}T10:00:00.00", "storeName": "Botiga"} for i, (_, total, day) in RECEIPTS.items()]
        rows.append({"totalAmount": 0.0, "storeId": "0", "posDateTime": "2026-01-02", "posId": "-66", "transId": "9",
                     "startDateTime": "2026-01-02T10:00:00.163", "storeName": "Default Value"})
        return web.json_response({"responseData": {"details": rows}})

    async def ticket(self, r):
        if not self.allowed(r):
            return web.json_response({}, status=401)
        self.downloads.append(r.match_info["id"])
        return web.json_response({"responseData": base64.b64encode(self.images[r.match_info["id"]]).decode()})

    async def sitemap(self, r):
        if self.catalog_down:
            return web.Response(status=403)
        return web.Response(text="".join(
            f"<url><loc>https://shop/products/{slug}/{i}</loc><image:image><image:loc>https://shop/{i}.jpg</image:loc></image:image></url>"
            for i, slug in enumerate(("marca-arròs-rodó-1kg-paquet", "altra-llet-sencera"), 1)), content_type="text/xml")
