"""Price history per product. No Home Assistant imports, so it can be tested anywhere."""
from __future__ import annotations


def _match(name, per_kg, catalog, picked, matches):
    """(shop product, sure): what someone picked, else what matching.py found, else the closest name."""
    found = matches.get(f"{name} (kg)" if per_kg else name)
    if hit := catalog.get(picked.get(catalog.norm(name))):
        return ({**hit, "name": found["name"]} if found and found["id"] == hit["id"] else hit), True
    if found is None:
        return catalog.match(name)
    hit = catalog.get(found["id"])
    return ({**hit, "name": found["name"]}, found["sure"]) if hit else (None, False)


def _sure_id(name, per_kg, catalog, picked, matches):
    """Shop id of a receipt name, if there is no doubt about it."""
    if catalog and (i := picked.get(catalog.norm(name))):
        return i
    found = matches.get(f"{name} (kg)" if per_kg else name) or {}
    return found.get("sure") and found["id"]


def build(receipts: list, aliases: dict, variable: list, catalog=None, picked=None, matches=None) -> list[dict]:
    """One entry per product, most bought first. `receipts` go oldest to newest."""
    products: dict[str, dict] = {}
    first: dict[tuple, str] = {}  # names of one shop product go under the first one seen
    for r in receipts:
        if not r["ok"]:
            continue
        seen = set()
        for item in r["items"]:
            name = aliases.get(item["name"], item["name"])
            key = f"{name} (kg)" if item["per_kg"] else name
            if i := _sure_id(name, item["per_kg"], catalog, picked or {}, matches or {}):
                key = first.setdefault((i, item["per_kg"]), key)
            p = products.setdefault(key, {"name": key, "receipt_names": [], "keys": set(), "bought": 0, "history": []})
            if item["name"] not in p["receipt_names"]:
                p["receipt_names"].append(item["name"])
            p["keys"].add(f"{name} (kg)" if item["per_kg"] else name)
            if key in seen:
                continue  # same product several times on one receipt is one price point
            seen.add(key)
            p["bought"] += 1
            p["history"].append({"date": r["when"][:10], "price": item["price"], "store": r["store"], "who": r["who"]})
    for p in products.values():
        h = p["history"]
        p["price"], p["date"] = h[-1]["price"], h[-1]["date"]
        p["variable"] = not p.pop("keys").isdisjoint(variable)
        p["change"] = round(p["price"] - h[-2]["price"], 2) if len(h) > 1 and not p["variable"] else 0
        found = [m for n in p["receipt_names"] if catalog and (m := _match(n, p["name"].endswith(" (kg)"), catalog, picked or {}, matches or {}))[0]]
        p["labels"] = {n: catalog.accents(n) if catalog else n for n in p["receipt_names"]}
        p["label"] = catalog.accents(p["name"]) if catalog else p["name"]
        hit, sure = max(found, key=lambda m: m[1], default=(None, False))
        p["shop_id"], p["sure"] = hit["id"] if hit else "", sure
        p["icon"] = next((i for n in p["receipt_names"] if (i := (matches or {}).get(
            f"{n} (kg)" if p["name"].endswith(" (kg)") else n, {}).get("icon"))), "")
        p["shop_name"] = hit["name"] if hit else ""
        p["image"], p["full_name"] = hit["image"] if hit else "", hit["name"] if sure else p["label"]
    return sorted(products.values(), key=lambda p: (-p["bought"], p["name"]))
