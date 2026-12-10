"""Product search in the shop catalog. No Home Assistant imports, so it can be tested anywhere."""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
import html
import re
import unicodedata


def parse_sitemap(text):
    out = []
    for block in text.split("<url>")[1:]:
        m = re.search(r"<loc>[^<]*/products/([^/<]+)/(\d+)</loc>", block)
        if m:
            img = re.search(r"<image:loc>(https://[^<]+)</image:loc>", block)
            out.append([html.unescape(m[1]), m[2], html.unescape(img[1]) if img else ""])
    return out


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("·", "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


class Catalog:
    norm = staticmethod(norm)

    def __init__(self, rows):
        self._rows = sorted((norm(slug), slug, pid, img) for slug, pid, img in rows)
        self._keys = [r[0] for r in self._rows]
        self._ids = {r[2]: r for r in self._rows}
        words = Counter(w for r in self._rows for w in r[1].lower().split("-") if not w.isascii())
        self._accents = {re.sub(r"[^\x00-\x7f]", "+", w): w for w, _ in reversed(words.most_common())}  # commonest wins

    def accents(self, text):
        """Store tills print "+" for accented letters: CAF+ is CAFÈ."""
        return re.sub(r"[\w+]*\+[\w+]*", lambda m: self._accents.get(m[0].lower(), "").upper() or m[0], text)

    @staticmethod
    def _out(row):
        name = row[1].replace("-", " ")
        return {"id": row[2], "slug": row[1], "name": name[:1].upper() + name[1:], "image": row[3]}

    def match(self, receipt_name):
        """(product, sure) for a shortened receipt name. When not sure, only its picture is good enough to use."""
        key = norm(receipt_name)
        if len(key) < 8:
            return None, False
        i = bisect_left(self._keys, key)
        hits = [r for r in self._rows[i : i + 2] if r[0].startswith(key)]
        if hits:
            return self._out(hits[0]), len(key) >= 12 and (hits[0][0] == key or len(hits) == 1)
        # store receipts order the words differently, and print "+" for an accented letter
        words = []
        for token in receipt_name.split():
            words += [norm(max(token.split("+"), key=len))] if "+" in token else [f"-{w}" for w in norm(token).split("-") if w]
        if len(words) < 2:
            return None, False
        hits = {r[0]: r for r in self._rows if all(w in f"-{r[0]}" for w in words)}
        return (self._out(hits[min(hits, key=len)]), False) if 0 < len(hits) <= 6 else (None, False)

    def exact(self, name):
        i = bisect_left(self._keys, key := norm(name))
        return self._out(self._rows[i]) if key and i < len(self._keys) and self._keys[i] == key else None

    def __contains__(self, product_id):
        return product_id in self._ids

    def get(self, product_id):
        return self._out(self._ids[product_id]) if product_id in self._ids else None

    def having(self, starts):
        """Ids of the products with a word starting with each of these."""
        return [r[2] for r in self._rows if all(f"-{w}" in f"-{r[0]}" for w in starts)]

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
