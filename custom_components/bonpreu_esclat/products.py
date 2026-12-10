"""Pure logic: price history per product, catalog lookup. No Home Assistant imports, so it can be tested anywhere."""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("·", "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


class Catalog:
    def __init__(self, rows):
        self._rows = sorted((norm(slug), slug, pid, img) for slug, pid, img in rows)
        self._keys = [r[0] for r in self._rows]

    @staticmethod
    def _out(row):
        name = row[1].replace("-", " ")
        return {"id": row[2], "slug": row[1], "name": name[:1].upper() + name[1:], "image": row[3]}

    def match(self, receipt_name):
        """Catalog product for a (shortened) receipt name, only when there is no doubt."""
        key = norm(receipt_name)
        if len(key) < 12:
            return None
        i = bisect_left(self._keys, key)
        hits = [r for r in self._rows[i : i + 2] if r[0].startswith(key)]
        if hits and (hits[0][0] == key or len(hits) == 1):
            return self._out(hits[0])
        return None

    def search(self, query, limit=20):
        words = norm(query).split("-")
        if len("".join(words)) < 3:
            return []
        hits = []
        for r in self._rows:
            if all(w in r[0] for w in words):
                whole = sum(f"-{w}-" in f"-{r[0]}-" for w in words)
                hits.append((-whole, len(r[0]), r))
        return [self._out(r) for *_, r in sorted(hits)[:limit]]


def build(receipts: dict, aliases: dict, variable: list, catalog: Catalog | None = None) -> list[dict]:
    """One entry per product, most bought first, with its price history oldest to newest."""
    products: dict[str, dict] = {}
    for r in sorted(receipts.values(), key=lambda r: r["when"]):
        if not r["ok"]:
            continue
        seen = set()
        for item in r["items"]:
            name = aliases.get(item["name"], item["name"])
            key = f"{name} (kg)" if item["per_kg"] else name
            p = products.setdefault(key, {"name": key, "receipt_names": [], "bought": 0, "history": []})
            if item["name"] not in p["receipt_names"]:
                p["receipt_names"].append(item["name"])
            if key in seen:
                continue  # same product several times on one receipt is one price point
            seen.add(key)
            p["bought"] += 1
            p["history"].append({"date": r["when"][:10], "price": item["price"], "store": r["store"]})
    for p in products.values():
        h = p["history"]
        p["price"], p["date"] = h[-1]["price"], h[-1]["date"]
        p["variable"] = p["name"] in variable
        p["change"] = round(p["price"] - h[-2]["price"], 2) if len(h) > 1 and not p["variable"] else 0
        hit = catalog and next((m for n in p["receipt_names"] if (m := catalog.match(n))), None)
        p["image"], p["full_name"] = (hit["image"], hit["name"]) if hit else ("", p["name"])
    return sorted(products.values(), key=lambda p: (-p["bought"], p["name"]))
