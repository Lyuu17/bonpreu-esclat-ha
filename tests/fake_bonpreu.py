"""A pretend Bonpreu server: sign-in with emailed PIN, rotating tokens, receipts and catalog. All data is invented."""
import base64
import hashlib
import io
import json
import pathlib

from aiohttp import web
import numpy as np
from PIL import Image

PORT = 9911
PEOPLE = {"anna": ("101", "102", "103"), "biel": ("102", "201")}  # they share a card: both see 102
BASE = f"http://localhost:{PORT}/"
APP = "cat.bonpreuesclat://oauth/callback"
GLYPHS = pathlib.Path(__file__).resolve().parent.parent / "custom_components/bonpreu_esclat/glyphs.npz"

RECEIPTS = {
    "101": ([""] * 30 + ["MARCA Arros rodo 1kg              2.00", "MARCA Llet sencera                1.25",
             "Cost de Servei                    3.00", "TOTAL DESCOMPTES: -1.00", "TOTAL:                            5.25"],
            5.25, "2026-01-01"),
    "102": (["POMES", "0.500kg NET X 2.40/kg 1.20", "MARCA Arros rodo 1kg              3.00", "2 unitats x 1.50",
             "TOTAL                             4.20"], 4.20, "2026-01-08"),
    "201": (["MARCA Arros rodo 1kg              1.75", "TOTAL                             1.75"], 1.75, "2026-01-10"),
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
        self.refresh, self.access, self.count, self.challenge, self.state, self.user = {}, {}, 0, None, None, None
        self.downloads = []
        self.images = {i: draw(lines) for i, (lines, _, _) in RECEIPTS.items()}
        self.catalog_down = False
        self.forge = ""
        self.shop = FakeShop(self)

    async def start(self):
        app = web.Application()
        app.add_routes([
            web.get("/realm/oidc/auth", self.auth), web.post("/realm/post", self.post),
            web.get("/realm/pin", self.pin_page), web.post("/realm/pin", self.pin_post),
            web.post("/realm/oidc/token", self.token), web.get("/api/loyalty/transactions", self.transactions),
            web.get("/api/loyalty/transactions/ticket/{store}/{day}/{pos}/{id}/{start}", self.ticket),
            web.get("/sitemap.xml", self.sitemap), *self.shop.routes()])
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        await web.TCPSite(self._runner, "localhost", PORT).start()

    async def stop(self):
        await self._runner.cleanup()

    def point(self, const):
        """Send the integration's requests here."""
        const.REALM, const.OIDC = f"{BASE}realm/", f"{BASE}realm/oidc"
        const.API, const.SITEMAP = f"{BASE}api", f"{BASE}sitemap.xml"
        const.SHOP_API, const.SHOP_WEB = f"{BASE}shop/", f"{BASE}web/"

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
        self.user, self.shop.login = d["username"].split("@")[0], d["username"].split("@")[0]
        raise web.HTTPFound("/realm/pin" if self.ask_pin else self.done())

    def done(self):
        return f"{APP}?code=CODE&state={self.forge}{self.state}"

    async def pin_page(self, r):
        return html('<form id="kc-email-totp-code-login-form" class="x" action="/realm/pin?x=1&amp;y=2" method="post">'
                    '<input type="hidden" name="operation" value="verify"/><input type="text" id="code" name="code"/></form>'
                    '<form action="/realm/pin"><input type="hidden" name="operation" value="alternatives"></form>')

    async def pin_post(self, r):
        d = await r.post()
        assert d["operation"] == "verify"
        if d["code"] != self.pin:
            return await self.pin_page(r)
        if self.shop.pinning:
            self.shop.pinning = False
            raise web.HTTPFound(self.shop.handed_back())
        raise web.HTTPFound(self.done())

    async def token(self, r):
        d = await r.post()
        if d["grant_type"] == "authorization_code":
            sent = base64.urlsafe_b64encode(hashlib.sha256(d["code_verifier"].encode()).digest()).rstrip(b"=").decode()
            assert d["code"] == "CODE" and sent == self.challenge and d["redirect_uri"] == APP
            user = self.user
        elif not (user := self.who(self.refresh, d["refresh_token"])):
            return web.json_response({"error": "invalid_grant"}, status=400)
        self.count += 1
        body = base64.urlsafe_b64encode(json.dumps({"sub": f"id-{user}", "given_name": user.title()}).encode())
        self.refresh[user], self.access[user] = f"REFRESH{self.count}", f"{self.count}.{body.rstrip(b'=').decode()}.sig"
        return web.json_response({"access_token": self.access[user], "refresh_token": self.refresh[user], "refresh_expires_in": 0})

    @staticmethod
    def who(tokens, token):
        return next((u for u, t in tokens.items() if t == token), None)

    # --- app data ------------------------------------------------------------
    def allowed(self, r):
        user = self.who(self.access, r.headers.get("Authorization", "").removeprefix("Bearer "))
        assert r.cookies.get("ACCOUNT") in (None, user), "accounts got mixed up"
        return user

    def answer(self, user, data):
        r = web.json_response({"responseData": data})
        r.set_cookie("ACCOUNT", user)
        return r

    async def transactions(self, r):
        if not (user := self.allowed(r)):
            return web.json_response({}, status=401)
        rows = [{"totalAmount": total, "storeId": "3996", "posDateTime": day, "posId": "1", "transId": i,
                 "startDateTime": f"{day}T10:00:00.00", "storeName": "Botiga"} for i in PEOPLE[user] for _, total, day in [RECEIPTS[i]]]
        rows.append({"totalAmount": 0.0, "storeId": "0", "posDateTime": "2026-01-02", "posId": "-66", "transId": "9",
                     "startDateTime": "2026-01-02T10:00:00.163", "storeName": "Default Value"})
        return self.answer(user, {"details": rows})

    async def ticket(self, r):
        if not (user := self.allowed(r)):
            return web.json_response({}, status=401)
        self.downloads.append(r.match_info["id"])
        return self.answer(user, base64.b64encode(self.images[r.match_info["id"]]).decode())

    async def sitemap(self, r):
        if self.catalog_down:
            return web.Response(status=403)
        return web.Response(text="".join(
            f"<url><loc>https://shop/products/{slug}/{i}</loc><image:image><image:loc>https://shop/{i}.jpg</image:loc></image:image></url>"
            for i, slug in enumerate(("marca-arròs-rodó-1kg-paquet", "altra-llet-sencera"), 1)), content_type="text/xml")


class FakeShop:
    """The online shop: devices, prices without signing in, and one cart per person."""

    PRODUCTS = {"1": ("MARCA Arròs rodó 1kg paquet", "1.50", "2a unitat 50% de descompte"), "2": ("ALTRA Llet sencera", "1.10", None)}

    def __init__(self, bonpreu):
        self.bonpreu, self.login, self.state = bonpreu, None, "STATE-1234"
        self.device, self.access, self.refresh, self.carts = None, {}, {}, {}
        self.broken = self.forged = self.ask_pin = self.pinning = self.sold_out = False
        self.count, self.orders, self.posts, self.no_cart, self.returned = 0, [], 0, False, False

    def routes(self):
        return [web.get("/shop/v1/mobileDevice/{id}", self.get_device), web.put("/shop/v1/mobileDevice/{id}", self.put_device),
                web.get("/shop/v1/authorize/uris", self.uris), web.post("/shop/v1/authorize", self.exchange),
                web.post("/shop/v1/authorize/refresh", self.renew), web.put("/shop/v1/products", self.products), web.get("/shop/v4/products/search", self.search),
                web.get("/shop/v1/carts/active", self.cart), web.post("/shop/v2/carts/active", self.add), web.get("/shop/v2/orders/{id}", self.order),
                web.get("/web/authorize", self.authorize), web.get("/web/sso-login", self.sso), web.get("/web/sso-login/auth", self.sso_auth)]

    def token(self, r):
        return r.headers["Authorization"].removeprefix("token:")

    def is_device(self, r):
        assert r.headers["x-api-key"] and r.headers["BannerId"] and "Mozilla" not in r.headers["User-Agent"]
        return self.device and self.token(r) == "DEVICE"

    async def get_device(self, r):
        if self.device != r.match_info["id"]:
            return web.json_response({"reason": "DEVICE_NOT_REGISTERED"}, status=404)
        return web.json_response({"token": "DEVICE"})

    async def put_device(self, r):
        assert (await r.post())["deviceModel"] == "Home Assistant"
        self.device = r.match_info["id"]
        return web.Response(status=201, text='"made"')

    async def uris(self, r):
        if not self.is_device(r):
            return web.Response(status=401)
        return web.json_response({"authenticationUri": f"{BASE}web/authorize?client_id=mobile", "state": self.state})

    async def authorize(self, r):
        assert r.query["redirect_uri"] == "bonpreu-atm://login"
        if self.broken:
            return web.Response(status=500)
        if self.ask_pin:
            self.pinning = True
            raise web.HTTPFound("/realm/pin")
        raise web.HTTPFound(self.handed_back())

    def handed_back(self):
        return "/web/sso-login?code=a%2Bb"

    async def sso(self, r):
        return html("<p>one moment</p>")

    async def sso_auth(self, r):
        wrapped = base64.b64encode(("evil" if self.forged else self.state).encode()).decode().rstrip("=")
        raise web.HTTPFound(f"bonpreu-atm://login?code=A+B&state=mobile_x_{wrapped}_uuid")

    def tokens(self, user):
        self.count += 1
        self.access[user], self.refresh[user] = f"SA{self.count}", f"SR{self.count}"
        return web.json_response({"token": self.access[user], "refreshToken": self.refresh[user]})

    async def exchange(self, r):
        assert self.is_device(r) and await r.json() == {"authorizationCode": "A+B", "redirectUri": "bonpreu-atm://login"}
        return self.tokens(self.login)

    async def renew(self, r):
        if not self.is_device(r):
            return web.Response(status=401)
        user = FakeBonpreu.who(self.refresh, (await r.json())["refreshToken"])
        return self.tokens(user) if user else web.Response(status=401)

    async def search(self, r):
        if not self.is_device(r) or self.broken:
            return web.Response(status=500)
        each = lambda i, size: {"productId": "x", "product": {  # noqa: E731
            "retailerProductId": i, "description": "ALTRA Llet sencera", "size": size, "price": {"each": {"amount": "1.10"}}}}
        return web.json_response({"productGroups": [{"type": "featured", "products": [each("1", "ad")]},
            {"type": "cluster", "products": [each("2", "1L"), each("2", "1L"), each("999", "not in the catalog")]}]})

    async def products(self, r):
        if not self.is_device(r) or self.broken:
            return web.Response(status=500)
        return web.json_response({"items": [{"retailerProductId": "odd", "price": None}, *(
            {"retailerProductId": i, "description": self.PRODUCTS[i][0], "available": not self.sold_out,
             "price": {"each": {"currency": "EUR", "amount": self.PRODUCTS[i][1]}, "per": ""},
             "promotions": [{"promotionId": "x", "description": self.PRODUCTS[i][2]}] if self.PRODUCTS[i][2] else []}
            for i in await r.json() if i in self.PRODUCTS)]})

    def basket(self, r):
        user = FakeBonpreu.who(self.access, self.token(r))
        return self.carts.setdefault(user, {}) if user else None

    async def cart(self, r):
        if (have := self.basket(r)) is None:
            return web.Response(status=401)
        if self.no_cart:
            return web.Response(status=404)
        return web.json_response({"items": [{"quantity": n, "product": {"retailerProductId": i}} for i, n in have.items()],
                                  "groups": [{"retailerProductId": i, "quantity": n} for i, n in have.items()],
                                  "totals": {"itemPriceAfterPromos": {"amount": "4.50"}}})

    async def order(self, r):
        if not FakeBonpreu.who(self.access, self.token(r)):
            return web.Response(status=401)
        if r.match_info["id"] == "recent":
            return web.json_response({"upcoming": [], "delivered": self.orders})
        if r.match_info["id"] == "bad":
            return web.json_response({})
        assert r.match_info["id"] == "o-1"

        def item(i, name, n):
            return {"retailerProductId": i, "name": name, "quantity": n, "prices": {"retail": {"amount": str(n * 1.25)}}}
        return web.json_response({"groupedProducts": {"products": [
            {"retailerProductId": "2", "name": "MARCA Arros rodo 1kg", "quantity": 1, "prices": {"retail": {"amount": "1.50"}}}],
            "substitutes": [{**item("8", "Cols", 2), "substitutes": [{**item("9", "Naps", 2), "status": "ACCEPTED"}]},
                            {**item("5", "Pa", 1), "substitutes": [{**item("6", "Pa dolç", 1), "status": "REJECTED"}]}],
            "missings": [item("7", "Sal", 1)], "returns": [item("4", "Oli", 1)] if self.returned else []}})

    async def add(self, r):
        if (have := self.basket(r)) is None:
            return web.Response(status=401)
        self.posts += 1
        for x in await r.json():
            if not self.sold_out:
                have[x["retailerProductId"]] = have.get(x["retailerProductId"], 0) + x["delta"]
        return web.json_response({})
