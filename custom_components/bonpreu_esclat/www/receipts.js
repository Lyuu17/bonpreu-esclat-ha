// The list of receipts, whoever bought them.
import { day, el, eur } from "./dom.js";
import { picture } from "./row.js";

// One line per product and price, however many times the receipt repeats it.
export function unify(items) {
  const lines = new Map();
  for (const i of items) {
    const key = JSON.stringify([i.name, i.price, i.per_kg]), old = lines.get(key);
    if (!old) lines.set(key, { ...i });
    else {
      old.qty = Math.round((old.qty + i.qty) * 1000) / 1000;
      old.amount = Math.round((old.amount + i.amount) * 100) / 100;
    }
  }
  return [...lines.values()];
}

export function receiptNodes(list, products) {
  // what the shop calls it; plain receipt text when the product is not found
  const found = new Map(products.filter((p) => p.shop_name).flatMap((p) => p.receipt_names.map((n) => [n, p])));
  const line = (i) => {
    const amount = i.per_kg ? `${i.qty} kg × ${eur(i.price)}` : i.qty > 1 ? `${i.qty} × ${eur(i.price)}` : "";
    const p = found.get(i.name), cost = el("span", { className: "cost", textContent: `${amount}  ${eur(i.amount)}` });
    if (!p) return el("div", { className: "row line" }, el("div", { className: "main", textContent: i.name }), cost);
    return el("div", { className: "row line" }, picture(p.image), el("div", { className: "main" },
      el("div", { textContent: p.shop_name }), el("div", { className: "sub", textContent: i.name })), cost);
  };
  const extra = (name, n, style = "") => (n ? [el("div", { className: `extra ${style}` }, el("span", { textContent: name }), el("span", { textContent: eur(n) }))] : []);
  const people = new Set(list.map((r) => r.who)).size > 1;
  return [...(list.length ? [el("h3", { textContent: "Receipts" })] : []), ...list.map((r) => el("details", {},
    el("summary", {}, `${day(r.when.slice(0, 10))} · ${people && r.who ? `${r.who} · ` : ""}${eur(r.total)}`),
    el("div", { className: "sub", textContent: r.ok ? r.store : `${r.store} · could not be read completely` }),
    ...unify(r.items).map(line), el("div", { className: "extras" }, ...extra("Delivery", r.service),
      ...extra("Discount", r.discount, "down"), ...extra("Total", r.total, "sum"))))];
}
