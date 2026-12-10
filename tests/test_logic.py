"""Run: python tests/test_logic.py (invented data, no Home Assistant needed)."""
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "bonpreu_esclat"))
from catalog import Catalog  # noqa: E402
from matching import candidates, choose, from_order  # noqa: E402
from parse import drop_label, parse  # noqa: E402
from products import build  # noqa: E402

online = parse(["MARCA Arros rodo 1kg    2.00", "MARCA Arros rodo 1kg    2.00", "Cost de Servei    3.00",
                "TOTAL DESCOMPTES: -1.00", "TOTAL:    6.00"])
assert online["ok"] and online["discount"] == -1 and online["service"] == 3

store = parse(["POMES", "0.500kg NET X 2.40/kg 1.20", "MARCA Arros rodo 1kg    3.00", "2 unitats x 1.50",
               "DTE FIDEL    -0.20", "TOTAL    4.00"])
assert store["ok"] and store["items"][0] == {"name": "POMES", "qty": 0.5, "price": 2.4, "amount": 1.2, "per_kg": True}
assert not parse(["MARCA Arros    2.00", "TOTAL    3.00"])["ok"]

receipts = [{"when": "2026-01-01T10:00", "store": "A", "who": "Anna", **online},
            {"when": "2026-01-08T10:00", "store": "B", "who": "Biel", **store},
            {"when": "2026-01-09T10:00", "store": "B", "who": "Biel", "ok": False, "items": [{"name": "X"}]}]
cat = Catalog([["marca-arròs-rodó-1kg-paquet", "1", "img"], ["altra-llet", "2", ""]])
out = {p["name"]: p for p in build(receipts, {}, [], cat)}
rice = out["MARCA Arros rodo 1kg"]
assert rice["bought"] == 2 and rice["price"] == 1.5 and rice["change"] == -0.5 and rice["image"] == "img"
assert [h["who"] for h in rice["history"]] == ["Anna", "Biel"]
assert set(out) == {"MARCA Arros rodo 1kg", "POMES (kg)"}
assert build(receipts, {}, ["MARCA Arros rodo 1kg"])[0]["change"] == 0
assert "Fruita (kg)" in {p["name"] for p in build(receipts, {"POMES": "Fruita"}, [])}
assert [h["id"] for h in cat.search("arros rodo")] == ["1"] and cat.search("a") == [] and cat.match("altra") == (None, False)
assert cat.match("ARR+S RODO MARCA")[0]["id"] == "1" and not cat.match("ARR+S RODO MARCA")[1]
assert {p["name"]: p["shop_name"] for p in build(receipts, {}, [], cat)}["POMES (kg)"] == ""
assert build(receipts, {}, [], cat)[0]["shop_name"] == "Marca arròs rodó 1kg paquet"
assert build(receipts, {}, [], cat)[0]["full_name"] == "Marca arròs rodó 1kg paquet"

# every command the card calls exists in the integration
root = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "bonpreu_esclat"
card = (root / "www" / "bonpreu-esclat-card.js").read_text(encoding="utf-8")
used = set(re.findall(r'_ws\("(\w+)"', card)) | set(
    re.findall(r'type: "bonpreu_esclat/(\w+)"', (root / "www" / "list-card.js").read_text(encoding="utf-8")))
assert "`bonpreu_esclat/${type}`" in card and used
assert used == set(re.findall(r'f"\{DOMAIN\}/(\w+)"', (root / "websocket.py").read_text(encoding="utf-8"))), used
assert [drop_label(n) for n in ("1Q Pit", "MARCA 1Q Platan", "A1Q B", "11Q B")] == ["Pit", "MARCA Platan", "A1Q B", "11Q B"]
till = Catalog([["cafè-càpsules", "5", ""], ["cafè-molt", "6", ""], ["cafó", "7", ""]])
assert till.accents("CAF+ C+PSULES L'OR S A+B 1+1") == "CAFÈ CÀPSULES L'OR S A+B 1+1"
cafe = [{"ok": True, "when": "2026-01-01", "store": "", "who": "", "items": [{"name": "CAF+ C+P", "per_kg": False, "price": 1}]}]
assert build(cafe, {}, [], till)[0]["full_name"] == "CAFÈ C+P"
p = build(cafe, {}, [], till, {"caf-c-p": "6"})[0]
assert (p["name"], p["full_name"], p["shop_id"], p["sure"]) == ("CAF+ C+P", "Cafè molt", "6", True)
# the price paid tells products apart
def sold(i, name, price, size="", unit=0):
    return i, {"id": i, "name": name, "price": price, "size": size, "unit": unit}
rows = Catalog([["marca-vi-negre", "1", ""], ["marca-vi-negre", "2", ""], ["marca-pizza-4-formatges", "3", ""], ["pebrot-verd", "4", ""]])
sells = dict([sold("1", "MARCA Vi negre", 3.99, "3L"), sold("2", "MARCA Vi negre", 1.1, "1L"), sold("3", "MARCA Pizza 4 formatges", 2.89), sold("4", "Pebrot verd", .39, "0.2KG", 2.49)])
def pick(name, price):
    hit, sure = choose(name, price, candidates(name, rows), rows, sells)
    return hit and hit["id"], sure
assert pick("MARCA Vi neg", 1.1) == ("2", True)  # right size
assert pick("MARCA Vi negre", 1.2) == ("2", False)  # price moved: only a guess
assert pick("FORMATGE MARCA 4 F", 2.25) == (None, False)  # too far off
assert pick("PEBROT VERD (kg)", 2.49) == ("4", True) and pick("PEBROT VERD", 9) == ("4", True)  # sold by weight
assert pick("SAL", 1) == (None, False)
# an online order's receipt
def line(name, price): return {"name": name, "price": price, "per_kg": False}
def goods(i, name, price): return {"id": i, "name": name, "price": price}
got = from_order([line("MARCA Cookies amb trossos de x", .75), line("Pit de pollastre", 4.39), line("MARCA Patates gajo", 1.35), line("MARCA Patates fregides", 1.35),
                  line("MARCA Ous frescos de gallines s", 2), line("Col", 1), line("MARCA Sal", .4), line("Nap", 1)],
                 [goods("1", "MARCA Cookies amb trossos de xocolata", .7), goods("2", "MARCA Pit de pollastre", 4.39), goods("3", "MARCA Patates tall gajo", 1.35),
                  goods("4", "MARCA Patates fregides gurmet", 1.35), goods("5", "MARCA Ous frescos de gallines soltes", 2), goods("6", "MARCA Ous frescos de gallines soltes L", 2),
                  goods("7", "Col u.", 1.5), goods("8", "MARCA Sucre", .4), goods("9", "Nap blanc", 1), goods("10", "Nap negre", 1)])
assert {n: p["id"] for n, p in got.items()} == {"MARCA Cookies amb trossos de x": "1", "Pit de pollastre": "2", "MARCA Patates gajo": "3", "MARCA Patates fregides": "4"}, got
m = {"ARROS": {"id": "2", "name": "Nom bonic", "sure": True}, "VI": {"id": ""}}
got = {p["name"]: (p["full_name"], p["shop_id"]) for p in build([{**cafe[0], "items": [{"name": n, "per_kg": False, "price": 1} for n in ("ARROS", "VI")]}], {}, [], rows, {}, m)}
assert got == {"ARROS": ("Nom bonic", "2"), "VI": ("VI", "")}, got
# two names of one shop product are one product, but never mix €/kg with the price of one
def line(when, name, price, per_kg=False):
    return {"ok": True, "when": when, "store": "", "who": "", "items": [{"name": name, "per_kg": per_kg, "price": price}]}
bought = [line("2026-01-01", "OUS M", 2), line("2026-01-02", "MARCA Ous", 3), line("2026-01-03", "OUS M", 9, True), line("2026-01-04", "Ous?", 4)]
m = {"OUS M": {"id": "1", "name": "Ous", "sure": True}, "MARCA Ous": {"id": "1", "name": "Ous", "sure": True},
     "OUS M (kg)": {"id": "1", "name": "Ous", "sure": True}, "Ous?": {"id": "1", "name": "Ous", "sure": False}}
got = {p["name"]: p for p in build(bought, {}, ["MARCA Ous"], rows, {}, m)}
assert {n: [h["price"] for h in p["history"]] for n, p in got.items()} == {"OUS M": [2, 3], "OUS M (kg)": [9], "Ous?": [4]}, got
assert got["OUS M"]["receipt_names"] == ["OUS M", "MARCA Ous"] and got["OUS M"]["variable"] and not got["Ous?"]["variable"]
assert "Ous?" not in {p["name"] for p in build(bought, {}, [], rows, {"ous": "1"}, m)}  # someone confirmed the guess
assert all(isinstance(v, (str, int, float, bool, list, dict)) for v in got["OUS M"].values())  # can be sent to the card
# the shipped list holds ids and names, nothing about who bought what
known = json.loads((root / "products.json").read_text(encoding="utf-8"))
assert known and all(set(p) - {"guess"} == {"id", "name"} and p["id"].isdigit() and p["name"] or set(p) == {"icon"} for p in known.values())
print("logic ok")
