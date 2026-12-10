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


def from_order(items, bought):
    """{receipt name: product} for the receipt of an online order. `bought`: [{id, name, price}]."""
    cut = lambda name: " ".join(name.split())[:30].strip().casefold()  # receipts show 30 letters
    lines, out = {}, {}
    for i in items:
        lines.setdefault(f"{i['name']} (kg)" if i["per_kg"] else i["name"], (i["name"], set()))[1].add(i["price"])
    left = {p["id"]: p for p in bought}
    by_name = {}
    for p in left.values():
        by_name.setdefault(cut(p["name"]), []).append(p)
    for key, (name, _) in list(lines.items()):
        if same := by_name.get(cut(name)):
            if len(same) == 1:
                out[key] = same[0]
            del lines[key]
            for p in same:
                left.pop(p["id"], None)

    def shared(name, p):
        """Words both have, brands (all capitals) aside."""
        theirs = norm(p["name"]).split("-")
        return sum(any(t.startswith(w) for t in theirs) for token in name.split() if not token.isupper()
                   for w in norm(token).split("-") if len(w) > 2)

    # other wording: same price, and most words in common
    while True:
        score = {(k, i): n for k, (name, prices) in lines.items() for i, p in left.items()
                 if any(abs(p["price"] - x) < 0.011 for x in prices) and (n := shared(name, p))}
        pair = next(((k, i) for (k, i), n in score.items()
                     if all(n > m for (k2, i2), m in score.items() if (k2 == k) != (i2 == i))), None)
        if not pair:
            return out
        out[pair[0]] = left.pop(pair[1])
        del lines[pair[0]]
