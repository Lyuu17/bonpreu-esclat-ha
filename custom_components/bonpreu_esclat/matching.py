"""Which shop product a receipt line is: its words narrow it down, the price you paid decides. No Home Assistant imports."""
from __future__ import annotations

import re

try:
    from .catalog import norm
except ImportError:  # tests import this file on its own
    from catalog import norm

TOO_VAGUE = 80  # shop products with the same words
NEAR = 0.25  # how far today's price may be from yours


def read_words(name, accents):
    """(words the shop's name must have, words that only help). Receipts cut words short, so these are beginnings."""
    must, may = [], []
    for token in accents(name.removesuffix(" (kg)")).split():
        if "+" in token:  # an accented letter we could not restore
            token = max(token.split("+"), key=len)
        for w in norm(token).split("-"):
            if w:
                (may if len(w) <= 2 or w[0].isdigit() or w == "pack" else must).append(w)
    return must, may


def candidates(name, catalog):
    must, may = read_words(name, catalog.accents)
    found = catalog.having(must) if must else []
    if len(found) > TOO_VAGUE:
        found = catalog.having(must + may)
    return found if len(found) <= TOO_VAGUE else []


def choose(name, price, ids, catalog, shop):
    """(shop product, sure) or (None, False). `shop`: {id: product with today's prices}."""
    per_kg = name.endswith(" (kg)")
    _, may = read_words(name, catalog.accents)

    def cost(p):
        return p["unit"] if per_kg else p["price"]

    def score(p):
        text = f"-{norm(p['name'] + ' ' + p['size'])}"
        return sum(f"-{w}" in text for w in may)

    pool = [shop[i] for i in ids if i in shop]
    same = [p for p in pool if abs(cost(p) - price) < 0.011]
    if same:
        best = max(map(score, same))
        same = [p for p in same if score(p) == best]
        return min(same, key=lambda p: len(p["name"])), len(same) == 1
    # packed by weight (sizes like 0.42KG): every pack costs something else
    near = [p for p in pool if abs(cost(p) - price) <= price * NEAR or (not per_kg and re.search(r"\dKG$", p["size"]))]
    if not near:
        return None, False
    p = min(near, key=lambda p: (norm(p["name"]) != norm(name), -score(p), abs(cost(p) - price)))
    return p, [norm(x["name"]) for x in pool].count(norm(name)) == 1 and norm(p["name"]) == norm(name)
