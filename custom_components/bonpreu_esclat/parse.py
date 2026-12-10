"""Turn receipt text lines into items. Two layouts: online orders and in-store tickets."""
from __future__ import annotations

import re

_ITEM = re.compile(r"^(\S.*?)\s{2,}(-?\d+\.\d{2})$")
_UNITS = re.compile(r"^(\d+)\s+unitats x\s+(\d+\.\d{2})$")
_WEIGHT = re.compile(r"^(\d+\.\d{3})kg NET X\s+(\d+\.\d{2})/kg\s+(\d+\.\d{2})$")
_TOTAL = re.compile(r"^TOTAL\s*:?\s+(\d+\.\d{1,2})$")
_DISCOUNT = re.compile(r"^TOTAL DESCOMPTES:\s*(-?\d+\.\d{1,2})$")


def drop_label(name: str) -> str:
    """Receipts put "1Q" in front of some fresh food. The shop does not use it."""
    return re.sub(r"\b1Q ", "", name)


def clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name.translate(str.maketrans("ÃË_", "ÇÓ/"))).strip(" /*-")
    return drop_label(re.sub(r"^(null|OFE) ", "", name))


def parse(lines: list[str]) -> dict:
    items, service, discount, total, pending = [], 0.0, 0.0, None, None
    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        if m := _DISCOUNT.match(s):
            discount = -abs(float(m[1]))
        elif m := _TOTAL.match(s):
            total = float(m[1])
            break
        elif m := _UNITS.match(s):
            if items:
                items[-1].update(qty=int(m[1]), price=float(m[2]))
        elif m := _WEIGHT.match(s):
            items.append({"name": clean_name(pending or "?"), "qty": float(m[1]), "price": float(m[2]),
                          "amount": float(m[3]), "per_kg": True})
            pending = None
        elif m := _ITEM.match(s):
            amount = float(m[2])
            if amount < 0:
                discount += amount
            elif m[1].startswith("Cost de Servei"):
                service += amount
            else:
                items.append({"name": clean_name(m[1]), "qty": 1, "price": amount, "amount": amount, "per_kg": False})
        else:
            pending = s
    got = round(sum(i["amount"] for i in items) + service + discount, 2)
    ok = total is not None and bool(items) and abs(got - total) < 0.011 and all(
        abs(i["qty"] * i["price"] - i["amount"]) < 0.02 for i in items)
    return {"items": items, "service": service, "discount": round(discount, 2), "total": total, "sum": got, "ok": ok}
