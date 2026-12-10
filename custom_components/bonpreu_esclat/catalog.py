"""Product search in the shop catalog. No Home Assistant imports, so it can be tested anywhere."""
from __future__ import annotations

from bisect import bisect_left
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
